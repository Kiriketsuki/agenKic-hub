"""Fold events into the current memory state.

The fold of a sorted event list is the definition of the state:

- Events apply in (ts, eid) order. The index applies a new batch to a saved
  state only when every new event sorts after the newest event it applied
  before. Otherwise it folds the whole log again. So the result never depends
  on the order in which lines arrive.
- An event that names a record which does not exist yet waits in `orphans`
  until that record appears. So clock skew between machines, such as an observe
  stamped earlier than its attempt, loses nothing. A waiting event shows as an
  anomaly until its record appears.
- When two observations of one attempt compete, the smaller (ts, eid) wins.
- An event that breaks a rule the schema cannot express becomes an anomaly.
  The fold skips it. `kioku rebuild --check` lists anomalies.

State holds its records in mappings. The full fold uses dicts. The index uses
mappings backed by SQLite rows, so an incremental update loads and writes only
the records that a new event names. `apply` marks each record it touches in
`dirty`.
"""

from dataclasses import dataclass, field
from typing import Any

from . import gate


class Orphans:
    """Events that wait for a record, keyed by the missing record ID."""

    def __init__(self):
        self.waiting: dict[str, list[dict]] = {}

    def add(self, missing: str, event: dict) -> None:
        self.waiting.setdefault(missing, []).append(event)

    def pop(self, missing: str) -> list[dict]:
        return self.waiting.pop(missing, [])

    def keys(self) -> list[str]:
        return list(self.waiting)

    def items(self):
        return self.waiting.items()


@dataclass
class State:
    facts: Any = field(default_factory=dict)
    problems: Any = field(default_factory=dict)
    attempts: Any = field(default_factory=dict)
    aliases: dict = field(default_factory=dict)
    anomalies: list = field(default_factory=list)
    orphans: Any = field(default_factory=Orphans)
    seen: Any = field(default_factory=set)
    dirty: set = field(default_factory=set)

    def resolve(self, problem_id: str) -> str:
        seen = set()
        while problem_id in self.aliases and problem_id not in seen:
            seen.add(problem_id)
            problem_id = self.aliases[problem_id]
        return problem_id


def key(event: dict) -> str:
    """Return the sort key. ts has a fixed width, so string order is time order."""
    return f"{event['ts']} {event['eid']}"


def _scope(event: dict) -> dict:
    return {"account": event["account"], "repo": event["repo"]}


def _fact_put(state: State, e: dict) -> str | None:
    old = state.facts.get(e["id"])
    state.facts[e["id"]] = {
        "id": e["id"], "type": e["type"], "name": e["name"],
        "description": e.get("description", ""), "body": e["body"],
        "source": e.get("source"), **_scope(e),
        "created": old["created"] if old else e["ts"],
        "updated": e["ts"], "retired": None, "actor": e["actor"],
    }
    state.dirty.add(("fact", e["id"]))
    return None


def _fact_retire(state: State, e: dict) -> str | None:
    fact = state.facts.get(e["id"])
    if fact is None:
        return e["id"]
    state.facts[e["id"]] = {**fact, "retired": e["reason"], "updated": e["ts"]}
    state.dirty.add(("fact", e["id"]))
    return None


def _problem_open(state: State, e: dict) -> str | None:
    if e["id"] in state.problems:
        state.anomalies.append(f"{e['eid']}: problem {e['id']} opened twice")
        return None
    state.problems[e["id"]] = {
        "id": e["id"], "name": e["name"], "slug": e.get("slug", ""),
        "notes": e.get("notes", ""), "domain": e.get("domain", ""),
        "opened_round": e["opened_round"], "source": e.get("source"),
        **_scope(e), "status": "open", "status_reason": "",
        "created": e["ts"], "updated": e["ts"], "cites": 0, "actor": e["actor"],
    }
    state.dirty.add(("problem", e["id"]))
    return None


def _problem(state: State, ident: str) -> dict | None:
    return state.problems.get(state.resolve(ident))


def _update_problem(state: State, pid: str, **changes) -> None:
    state.problems[pid] = {**state.problems[pid], **changes}
    state.dirty.add(("problem", pid))


def _problem_cite(state: State, e: dict) -> str | None:
    problem = _problem(state, e["problem"])
    if problem is None:
        return e["problem"]
    _update_problem(state, problem["id"], cites=problem["cites"] + 1)
    return None


def _problem_close(state: State, e: dict) -> str | None:
    problem = _problem(state, e["problem"])
    if problem is None:
        return e["problem"]
    _update_problem(state, problem["id"], status="closed", status_reason=e["reason"],
                    updated=e["ts"])
    return None


def _problem_merge(state: State, e: dict) -> str | None:
    for ident in (e["from"], e["into"]):
        if _problem(state, ident) is None:
            return ident
    source, target = state.resolve(e["from"]), state.resolve(e["into"])
    if source == target:
        state.anomalies.append(f"{e['eid']}: merge of {e['from']} into itself")
        return None
    state.aliases[source] = target
    _update_problem(state, source, status="merged", status_reason=target, updated=e["ts"])
    state.dirty.add(("problem", target))
    # Only the full fold runs a merge (see the module docstring), so a scan is fine.
    for aid, attempt in state.attempts.items():
        if state.resolve(attempt["problem"]) == target:
            state.dirty.add(("attempt", aid))
    return None


def _attempt_add(state: State, e: dict) -> str | None:
    problem = _problem(state, e["problem"])
    if problem is None:
        return e["problem"]
    if e["id"] in state.attempts:
        state.anomalies.append(f"{e['eid']}: attempt {e['id']} added twice")
        return None
    keys = ("id", "problem", "author", "round", "sample", "accepted", "backfilled",
            "what", "files", "predicted", "domain", "axis", "assumption")
    state.attempts[e["id"]] = {
        **{k: e.get(k, "") for k in keys}, **_scope(e),
        "created": e["ts"], "observation": None,
    }
    state.dirty.update({("attempt", e["id"]), ("problem", problem["id"])})
    return None


def _attempt_observe(state: State, e: dict) -> str | None:
    attempt = state.attempts.get(e["attempt"])
    if attempt is None:
        return e["attempt"]
    reason = gate.refusal(attempt["author"], e["judge"], e["evidence"])
    if reason:
        state.anomalies.append(f"{e['eid']}: observation of {e['attempt']} refused, {reason}")
        return None
    old = attempt["observation"]
    if old is not None:
        loser = max(key(old), key(e)).split(" ", 1)[1]
        state.anomalies.append(f"{loser}: second observation of {e['attempt']}, ignored")
        if key(old) < key(e):
            return None
    keys = ("judge", "evidence", "fixed", "missed", "passed", "total")
    observation = {**{k: e[k] for k in keys}, "ts": e["ts"], "eid": e["eid"]}
    state.attempts[e["attempt"]] = {**attempt, "observation": observation}
    state.dirty.add(("attempt", e["attempt"]))
    state.dirty.add(("problem", state.resolve(attempt["problem"])))
    return None


HANDLERS = {
    "fact.put": _fact_put,
    "fact.retire": _fact_retire,
    "problem.open": _problem_open,
    "problem.cite": _problem_cite,
    "problem.close": _problem_close,
    "problem.merge": _problem_merge,
    "attempt.add": _attempt_add,
    "attempt.observe": _attempt_observe,
}
CREATES = {"fact.put": "id", "problem.open": "id", "attempt.add": "id"}
# Ops that only the full fold may run, because they touch many records.
FULL_ONLY = {"problem.merge"}


def _run(state: State, event: dict) -> None:
    missing = HANDLERS[event["op"]](state, event)
    if missing is not None:
        state.orphans.add(missing, event)
        return
    created = event.get(CREATES.get(event["op"], ""), None)
    for ident in ([created] if created else []) + _released_by_merge(state, event):
        for orphan in sorted(state.orphans.pop(ident), key=key):
            _run(state, orphan)


def _released_by_merge(state: State, event: dict) -> list[str]:
    """A merge can make an alias name resolve, so release events that wait on it."""
    if event["op"] != "problem.merge":
        return []
    return [ident for ident in state.orphans.keys()
            if ident in state.aliases and _problem(state, ident) is not None]


def apply(state: State, event: dict) -> None:
    """Apply one event. A repeated event ID changes nothing."""
    if event["eid"] in state.seen:
        return
    state.seen.add(event["eid"])
    _run(state, event)


def fold(events: list[dict], state: State | None = None) -> State:
    state = state or State()
    for event in sorted(events, key=key):
        apply(state, event)
    return state


def waiting_anomalies(orphans) -> list[str]:
    return [f"{e['eid']}: {e['op']} names unknown record {missing}"
            for missing, events in orphans.items() for e in events]

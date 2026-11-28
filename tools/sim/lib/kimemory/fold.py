"""Fold events into the current memory state.

The fold gives the same state for any arrival order of the same events:

- An event that names a record which does not exist yet waits in `orphans`.
  It runs when that record appears. So clock skew between machines, such as an
  observe stamped earlier than its attempt, loses nothing.
- When two events compete, the one with the smaller (ts, eid) wins. This holds
  for repeated observations, and the newest put or retire of a fact wins.
- An event that breaks a rule the schema cannot express becomes an anomaly.
  The fold skips it. `sim rebuild --check` lists anomalies.

The index applies new events to a saved State, so `apply` must stay
incremental: it may touch only the records an event names. It marks each
touched record in `dirty`, and the index rewrites only those rows.
"""

from dataclasses import dataclass, field

from . import gate


@dataclass
class State:
    facts: dict = field(default_factory=dict)
    problems: dict = field(default_factory=dict)
    attempts: dict = field(default_factory=dict)
    aliases: dict = field(default_factory=dict)
    anomalies: list = field(default_factory=list)
    orphans: dict = field(default_factory=dict)
    seen: set = field(default_factory=set)
    dirty: set = field(default_factory=set)

    def resolve(self, problem_id: str) -> str:
        seen = set()
        while problem_id in self.aliases and problem_id not in seen:
            seen.add(problem_id)
            problem_id = self.aliases[problem_id]
        return problem_id

    def all_anomalies(self) -> list[str]:
        """Return recorded anomalies plus events still waiting for a record."""
        waiting = [f"{e['eid']}: {e['op']} names unknown record {missing}"
                   for missing, events in self.orphans.items() for e in events]
        return sorted(self.anomalies + waiting)


def _key(event: dict) -> tuple:
    return (event["ts"], event["eid"])


def _scope(event: dict) -> dict:
    return {"account": event["account"], "repo": event["repo"]}


def _fact_put(state: State, e: dict) -> str | None:
    old = state.facts.get(e["id"])
    if old and old["last"] > _key(e):
        return None
    state.facts[e["id"]] = {
        "id": e["id"], "type": e["type"], "name": e["name"],
        "description": e.get("description", ""), "body": e["body"],
        "source": e.get("source"), **_scope(e),
        "created": min(old["created"], e["ts"]) if old else e["ts"],
        "updated": e["ts"], "retired": None, "actor": e["actor"], "last": _key(e),
    }
    state.dirty.add(("fact", e["id"]))
    return None


def _fact_retire(state: State, e: dict) -> str | None:
    fact = state.facts.get(e["id"])
    if fact is None:
        return e["id"]
    if fact["last"] < _key(e):
        state.facts[e["id"]] = {**fact, "retired": e["reason"], "updated": e["ts"],
                                "last": _key(e)}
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
                    updated=max(problem["updated"], e["ts"]))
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
    _update_problem(state, source, status="merged", status_reason=target,
                    updated=max(state.problems[source]["updated"], e["ts"]))
    state.dirty.add(("problem", target))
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
            "what", "files", "predicted", "domain")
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
        loser = max(_key(old), _key(e))
        state.anomalies.append(
            f"{loser[1]}: second observation of {e['attempt']}, ignored")
        if _key(old) < _key(e):
            return None
    keys = ("judge", "evidence", "fixed", "missed", "passed", "total")
    observation = {**{k: e[k] for k in keys}, "ts": e["ts"], "eid": e["eid"]}
    state.attempts[e["attempt"]] = {**attempt, "observation": observation}
    state.dirty.add(("attempt", e["attempt"]))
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


def _run(state: State, event: dict) -> None:
    missing = HANDLERS[event["op"]](state, event)
    if missing is not None:
        state.orphans.setdefault(missing, []).append(event)
        return
    created = event.get(CREATES.get(event["op"], ""), None)
    for ident in ([created] if created else []) + _released_by_merge(state, event):
        waiting = state.orphans.pop(ident, [])
        for orphan in sorted(waiting, key=_key):
            _run(state, orphan)


def _released_by_merge(state: State, event: dict) -> list[str]:
    """A merge can make an alias name resolve, so release events that wait on it."""
    if event["op"] != "problem.merge":
        return []
    return [ident for ident in list(state.orphans)
            if ident in state.aliases and _problem(state, ident) is not None]


def apply(state: State, event: dict) -> None:
    """Apply one event. A repeated event ID changes nothing."""
    if event["eid"] in state.seen:
        return
    state.seen.add(event["eid"])
    _run(state, event)


def fold(events: list[dict], state: State | None = None) -> State:
    state = state or State()
    for event in sorted(events, key=_key):
        apply(state, event)
    return state

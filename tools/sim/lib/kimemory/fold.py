"""Fold the ordered event list into the current memory state.

The fold is pure. It takes events in (ts, eid) order and returns plain dicts,
so two clones with the same events produce the same state in any line order.
An event that breaks a rule the schema cannot express, such as a judge who is
also the author, becomes an anomaly. The fold skips it, and the CLI shows it.
"""

from dataclasses import dataclass, field


@dataclass
class State:
    facts: dict = field(default_factory=dict)
    problems: dict = field(default_factory=dict)
    attempts: dict = field(default_factory=dict)
    aliases: dict = field(default_factory=dict)
    anomalies: list = field(default_factory=list)

    def resolve(self, problem_id: str) -> str:
        seen = set()
        while problem_id in self.aliases and problem_id not in seen:
            seen.add(problem_id)
            problem_id = self.aliases[problem_id]
        return problem_id


def _scope(event: dict) -> dict:
    return {"account": event["account"], "repo": event["repo"]}


def _fact_put(state: State, e: dict) -> None:
    old = state.facts.get(e["id"], {})
    state.facts[e["id"]] = {
        "id": e["id"], "type": e["type"], "name": e["name"],
        "description": e.get("description", ""), "body": e["body"],
        "source": e.get("source"), **_scope(e),
        "created": old.get("created", e["ts"]), "updated": e["ts"],
        "retired": None, "actor": e["actor"],
    }


def _fact_retire(state: State, e: dict) -> None:
    fact = state.facts.get(e["id"])
    if fact is None:
        state.anomalies.append(f"{e['eid']}: retire of unknown fact {e['id']}")
        return
    state.facts[e["id"]] = {**fact, "retired": e["reason"], "updated": e["ts"]}


def _problem_open(state: State, e: dict) -> None:
    if e["id"] in state.problems:
        state.anomalies.append(f"{e['eid']}: problem {e['id']} opened twice")
        return
    state.problems[e["id"]] = {
        "id": e["id"], "name": e["name"], "slug": e.get("slug", ""),
        "notes": e.get("notes", ""), "domain": e.get("domain", ""),
        "opened_round": e["opened_round"], "source": e.get("source"),
        **_scope(e), "status": "open", "status_reason": "",
        "created": e["ts"], "updated": e["ts"], "cites": 0, "actor": e["actor"],
    }


def _problem_ref(state: State, e: dict, key: str = "problem") -> dict | None:
    pid = state.resolve(e[key])
    problem = state.problems.get(pid)
    if problem is None:
        state.anomalies.append(f"{e['eid']}: {e['op']} names unknown problem {e[key]}")
    return problem


def _problem_cite(state: State, e: dict) -> None:
    problem = _problem_ref(state, e)
    if problem:
        state.problems[problem["id"]] = {**problem, "cites": problem["cites"] + 1}


def _problem_close(state: State, e: dict) -> None:
    problem = _problem_ref(state, e)
    if problem:
        state.problems[problem["id"]] = {
            **problem, "status": "closed", "status_reason": e["reason"], "updated": e["ts"],
        }


def _problem_merge(state: State, e: dict) -> None:
    source, target = state.resolve(e["from"]), state.resolve(e["into"])
    if source == target or source not in state.problems or target not in state.problems:
        state.anomalies.append(f"{e['eid']}: bad merge {e['from']} -> {e['into']}")
        return
    state.aliases[source] = target
    state.problems[source] = {
        **state.problems[source], "status": "merged", "status_reason": target, "updated": e["ts"],
    }


def _attempt_add(state: State, e: dict) -> None:
    if _problem_ref(state, e) is None:
        return
    keys = ("id", "problem", "author", "round", "sample", "accepted", "backfilled",
            "what", "files", "predicted", "domain")
    state.attempts[e["id"]] = {
        **{k: e.get(k, "") for k in keys}, **_scope(e),
        "created": e["ts"], "observation": None,
    }


def _attempt_observe(state: State, e: dict) -> None:
    attempt = state.attempts.get(e["attempt"])
    if attempt is None:
        state.anomalies.append(f"{e['eid']}: observe of unknown attempt {e['attempt']}")
    elif e["judge"].strip().lower() == attempt["author"].strip().lower():
        state.anomalies.append(f"{e['eid']}: judge equals author on {e['attempt']}, ignored")
    elif attempt["observation"] is not None:
        state.anomalies.append(f"{e['eid']}: second observation of {e['attempt']}, ignored")
    else:
        keys = ("judge", "evidence", "fixed", "missed", "passed", "total")
        observation = {**{k: e[k] for k in keys}, "ts": e["ts"], "eid": e["eid"]}
        state.attempts[e["attempt"]] = {**attempt, "observation": observation}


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


def fold(events: list[dict]) -> State:
    state = State()
    for event in events:
        HANDLERS[event["op"]](state, event)
    return state

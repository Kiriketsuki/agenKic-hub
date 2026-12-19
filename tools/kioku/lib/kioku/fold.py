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
    fact_links: Any = field(default_factory=dict)
    sirke_loops: Any = field(default_factory=dict)
    sirke_records: Any = field(default_factory=dict)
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


def link_key(from_id: str, to_id: str, edge_type: str) -> str:
    return f"{from_id}|{to_id}|{edge_type}"


def split_link_key(key_text: str) -> tuple[str, str, str]:
    a, b, c = key_text.split("|", 2)
    return a, b, c


def _node_exists(state: State, ident: str) -> str | None:
    if ident in state.facts:
        return ident
    if _problem(state, ident) is not None:
        return state.resolve(ident)
    return None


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


def _fact_link(state: State, e: dict) -> str | None:
    src = _node_exists(state, e["from_id"])
    if src is None:
        return e["from_id"]
    dst = _node_exists(state, e["to_id"])
    if dst is None:
        return e["to_id"]
    reason = gate.fact_link_refusal(src, dst)
    if reason:
        state.anomalies.append(f"{e['eid']}: fact.link refused, {reason}")
        return None
    k = link_key(src, dst, e["edge_type"])
    old = state.fact_links.get(k)
    state.fact_links[k] = {
        "from_id": src,
        "to_id": dst,
        "edge_type": e["edge_type"],
        "note": e.get("note", ""),
        "weight": float(e["weight"]) if "weight" in e else 1.0,
        **_scope(e),
        "actor": e["actor"],
        "created": old["created"] if old else e["ts"],
        "updated": e["ts"],
    }
    state.dirty.add(("fact_link", k))
    return None


def _fact_unlink(state: State, e: dict) -> str | None:
    src = _node_exists(state, e["from_id"])
    if src is None:
        return e["from_id"]
    dst = _node_exists(state, e["to_id"])
    if dst is None:
        return e["to_id"]
    k = link_key(src, dst, e["edge_type"])
    if k in state.fact_links:
        state.fact_links.pop(k, None)
        state.dirty.add(("fact_link", k))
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
    for old_key, link in list(state.fact_links.items()):
        new_src = state.resolve(link["from_id"])
        new_dst = state.resolve(link["to_id"])
        if new_src == link["from_id"] and new_dst == link["to_id"]:
            continue
        state.fact_links.pop(old_key, None)
        state.dirty.add(("fact_link", old_key))
        if new_src == new_dst:
            continue
        new_key = link_key(new_src, new_dst, link["edge_type"])
        existing = state.fact_links.get(new_key)
        if existing is None or link["updated"] > existing["updated"]:
            created = min(existing["created"], link["created"]) if existing else link["created"]
            state.fact_links[new_key] = {**link, "from_id": new_src, "to_id": new_dst, "created": created}
            state.dirty.add(("fact_link", new_key))
        elif link["created"] < existing["created"]:
            state.fact_links[new_key] = {**existing, "created": link["created"]}
            state.dirty.add(("fact_link", new_key))
    for sid, loop in state.sirke_loops.items():
        pid = loop.get("problem_id")
        if pid and state.resolve(pid) != pid:
            state.sirke_loops[sid] = {**loop, "problem_id": state.resolve(pid)}
            state.dirty.add(("sirke_loop", sid))
    for rid, rec in state.sirke_records.items():
        pid = rec.get("problem_id")
        if pid and state.resolve(pid) != pid:
            state.sirke_records[rid] = {**rec, "problem_id": state.resolve(pid)}
            state.dirty.add(("sirke_record", rid))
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
    state.dirty.add(("attempt", e["id"]))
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
    return None


SIRKE_TERMINAL_STATUSES = {"winner", "merged-in", "closed", "escalated", "parked"}


def _check_sirke_links(state: State, e: dict) -> tuple[str | None, str | None]:
    """Validate optional problem_id/attempt_id references. Return (missing, resolved_pid)."""
    pid = e.get("problem_id")
    resolved_pid = None
    if pid is not None:
        if _problem(state, pid) is None:
            return pid, None
        resolved_pid = state.resolve(pid)
    aid = e.get("attempt_id")
    if aid is not None and aid not in state.attempts:
        return aid, None
    return None, resolved_pid


def _sirke_open(state: State, e: dict) -> str | None:
    sid = e["sirke_id"]
    if sid in state.sirke_loops:
        state.anomalies.append(f"{e['eid']}: sirke loop {sid} opened twice")
        return None
    missing, resolved_pid = _check_sirke_links(state, e)
    if missing is not None:
        return missing
    depth = e.get("depth", 0)
    max_depth = e.get("max_depth", 3)
    if depth > max_depth:
        state.anomalies.append(f"{e['eid']}: sirke.open depth {depth} exceeds max_depth {max_depth}")
        return None
    status = e.get("status", "open")
    state.sirke_loops[sid] = {
        "id": sid,
        "slug": e.get("slug", ""),
        "title": e["title"],
        "status": status,
        **_scope(e),
        "author": e["author"],
        "summary": e["summary"],
        "problem_id": resolved_pid,
        "attempt_id": e.get("attempt_id"),
        "max_depth": max_depth,
        "max_depth_seen": depth,
        "budget": e.get("budget", 6),
        "spoke_count": 0,
        "record_count": 1,
        "winner_record_id": None,
        "best_record_id": None,
        "legacy_id": e.get("legacy_id", ""),
        "used_axes": {},
        "created": e["ts"],
        "updated": e["ts"],
    }
    state.sirke_records[sid] = {
        "id": sid,
        "sirke_id": sid,
        "parent_record_id": None,
        "op": e["op"],
        "kind": "circle",
        "depth": depth,
        "axis": "",
        "status": status,
        "author": e["author"],
        "summary": e["summary"],
        "findings": list(e.get("findings", [])),
        "evidence": list(e.get("evidence", [])),
        "assumption": e.get("assumption", ""),
        "scores": None,
        "problem_id": resolved_pid,
        "attempt_id": e.get("attempt_id"),
        "winner_record_id": None,
        "best_record_id": None,
        "legacy_id": e.get("legacy_id", ""),
        **_scope(e),
        "created": e["ts"],
    }
    state.dirty.add(("sirke_loop", sid))
    state.dirty.add(("sirke_record", sid))
    return None


def _sirke_child_setup(state: State, e: dict) -> tuple[str | None, dict | None, str | None, str | None]:
    """Validate loop, parent, duplicate record ID, depth, and optional SIM links."""
    sid = e["sirke_id"]
    loop = state.sirke_loops.get(sid)
    if loop is None:
        return sid, None, None, None
    parent_id = e.get("parent_record_id") or sid
    parent = state.sirke_records.get(parent_id)
    if parent is None:
        return parent_id, None, None, None
    if parent["sirke_id"] != sid:
        state.anomalies.append(
            f"{e['eid']}: {e['op']} parent {parent_id} belongs to loop {parent['sirke_id']}, not {sid}"
        )
        return None, None, None, None
    if e["id"] in state.sirke_records:
        state.anomalies.append(f"{e['eid']}: sirke record {e['id']} added twice")
        return None, None, None, None
    missing, resolved_pid = _check_sirke_links(state, e)
    if missing is not None:
        return missing, None, None, None
    for ref_key in ("winner_record_id", "best_record_id"):
        ref_id = e.get(ref_key)
        if ref_id is not None:
            ref_rec = state.sirke_records.get(ref_id)
            if ref_rec is None:
                return ref_id, None, None, None
            if ref_rec["sirke_id"] != sid:
                state.anomalies.append(
                    f"{e['eid']}: {e['op']} {ref_key} {ref_id} belongs to loop {ref_rec['sirke_id']}, not {sid}"
                )
                return None, None, None, None
    if e["depth"] > loop["max_depth"]:
        state.anomalies.append(
            f"{e['eid']}: {e['op']} depth {e['depth']} exceeds loop max_depth {loop['max_depth']}"
        )
        return None, None, None, None
    return None, loop, parent_id, resolved_pid


def _append_sirke_record(
    state: State,
    e: dict,
    loop: dict,
    parent_id: str,
    resolved_pid: str | None,
    *,
    kind: str,
    axis: str = "",
    status: str,
    scores: dict | None = None,
    loop_updates: dict | None = None,
) -> None:
    sid = e["sirke_id"]
    rec_id = e["id"]
    state.sirke_records[rec_id] = {
        "id": rec_id,
        "sirke_id": sid,
        "parent_record_id": parent_id,
        "op": e["op"],
        "kind": kind,
        "depth": e["depth"],
        "axis": axis,
        "status": status,
        "author": e["author"],
        "summary": e["summary"],
        "findings": list(e.get("findings", [])),
        "evidence": list(e.get("evidence", [])),
        "assumption": e.get("assumption", ""),
        "scores": scores,
        "problem_id": resolved_pid,
        "attempt_id": e.get("attempt_id"),
        "winner_record_id": e.get("winner_record_id"),
        "best_record_id": e.get("best_record_id"),
        "legacy_id": e.get("legacy_id", ""),
        **_scope(e),
        "created": e["ts"],
    }
    updates = {
        "max_depth_seen": max(loop["max_depth_seen"], e["depth"]),
        "record_count": loop["record_count"] + 1,
        "updated": e["ts"],
        **(loop_updates or {}),
    }
    state.sirke_loops[sid] = {**loop, **updates}
    state.dirty.add(("sirke_record", rec_id))
    state.dirty.add(("sirke_loop", sid))


def _sirke_verdict(state: State, e: dict) -> str | None:
    missing, loop, parent_id, resolved_pid = _sirke_child_setup(state, e)
    if missing is not None or loop is None:
        return missing
    attempt_author = None
    if e.get("attempt_id"):
        attempt_author = state.attempts[e["attempt_id"]]["author"]
    reason = gate.sirke_verdict_refusal(e["author"], e.get("evidence"), attempt_author)
    if reason:
        state.anomalies.append(f"{e['eid']}: sirke.verdict refused, {reason}")
        return None
    loop_updates = {}
    if loop["status"] not in SIRKE_TERMINAL_STATUSES:
        loop_updates["status"] = e["status"]
    _append_sirke_record(
        state, e, loop, parent_id, resolved_pid,
        kind="verdict", status=e["status"], loop_updates=loop_updates,
    )
    return None


def _sirke_spoke(state: State, e: dict) -> str | None:
    missing, loop, parent_id, resolved_pid = _sirke_child_setup(state, e)
    if missing is not None or loop is None:
        return missing
    kind = e.get("kind", "spoke")
    axis = e["axis"]
    bucket = f"{parent_id}|{e['depth']}|{kind}"
    siblings = loop["used_axes"].get(bucket, [])
    reason = gate.sirke_axis_refusal(kind, e["depth"], axis, siblings)
    if reason:
        state.anomalies.append(f"{e['eid']}: sirke.spoke refused, {reason}")
        return None
    used_axes = loop["used_axes"]
    if axis:
        used_axes = {**used_axes, bucket: [*siblings, axis]}
    loop_updates = {"used_axes": used_axes}
    if kind == "spoke":
        loop_updates["spoke_count"] = loop["spoke_count"] + 1
    if loop["status"] in ("open", "no-go"):
        loop_updates["status"] = "running"
    _append_sirke_record(
        state, e, loop, parent_id, resolved_pid,
        kind=kind, axis=axis, status=e["status"], loop_updates=loop_updates,
    )
    return None


def _sirke_compare(state: State, e: dict) -> str | None:
    missing, loop, parent_id, resolved_pid = _sirke_child_setup(state, e)
    if missing is not None or loop is None:
        return missing
    ev_err = gate.sirke_evidence_refusal(e.get("evidence"))
    if ev_err:
        state.anomalies.append(f"{e['eid']}: sirke.compare refused, {ev_err}")
        return None
    sc_err = gate.sirke_scores_refusal(e.get("scores"))
    if sc_err:
        state.anomalies.append(f"{e['eid']}: sirke.compare refused, {sc_err}")
        return None
    _append_sirke_record(
        state, e, loop, parent_id, resolved_pid,
        kind="comparison", status=e.get("status", "closed"), scores=e["scores"],
    )
    return None


def _sirke_decide(state: State, e: dict) -> str | None:
    missing, loop, parent_id, resolved_pid = _sirke_child_setup(state, e)
    if missing is not None or loop is None:
        return missing
    ev_err = gate.sirke_evidence_refusal(e.get("evidence"))
    if ev_err:
        state.anomalies.append(f"{e['eid']}: sirke.decide refused, {ev_err}")
        return None
    loop_updates = {}
    # Branch-level "pruned" decisions do not overwrite the loop's overall status.
    if e["status"] != "pruned":
        loop_updates["status"] = e["status"]
    if e.get("winner_record_id"):
        loop_updates["winner_record_id"] = e["winner_record_id"]
    _append_sirke_record(
        state, e, loop, parent_id, resolved_pid,
        kind="decision", status=e["status"], scores=e.get("scores"),
        loop_updates=loop_updates,
    )
    return None


def _sirke_escalate(state: State, e: dict) -> str | None:
    missing, loop, parent_id, resolved_pid = _sirke_child_setup(state, e)
    if missing is not None or loop is None:
        return missing
    ev_err = gate.sirke_evidence_refusal(e.get("evidence"))
    if ev_err:
        state.anomalies.append(f"{e['eid']}: sirke.escalate refused, {ev_err}")
        return None
    status = e.get("status", "escalated")
    loop_updates = {}
    if loop["status"] not in ("winner", "merged-in", "closed"):
        loop_updates["status"] = status
    if e.get("best_record_id"):
        loop_updates["best_record_id"] = e["best_record_id"]
    _append_sirke_record(
        state, e, loop, parent_id, resolved_pid,
        kind="escalation", status=status, loop_updates=loop_updates,
    )
    return None


HANDLERS = {
    "fact.put": _fact_put,
    "fact.retire": _fact_retire,
    "fact.link": _fact_link,
    "fact.unlink": _fact_unlink,
    "problem.open": _problem_open,
    "problem.cite": _problem_cite,
    "problem.close": _problem_close,
    "problem.merge": _problem_merge,
    "attempt.add": _attempt_add,
    "attempt.observe": _attempt_observe,
    "sirke.open": _sirke_open,
    "sirke.verdict": _sirke_verdict,
    "sirke.spoke": _sirke_spoke,
    "sirke.compare": _sirke_compare,
    "sirke.decide": _sirke_decide,
    "sirke.escalate": _sirke_escalate,
}
CREATES = {
    "fact.put": "id",
    "problem.open": "id",
    "attempt.add": "id",
    "sirke.open": "sirke_id",
    "sirke.verdict": "id",
    "sirke.spoke": "id",
    "sirke.compare": "id",
    "sirke.decide": "id",
    "sirke.escalate": "id",
}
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

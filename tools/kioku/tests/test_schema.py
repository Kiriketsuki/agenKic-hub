"""The stdlib validator must agree with the reference jsonschema library."""

import copy

import pytest

from helpers import attempt, ev, fact, problem
from kioku import schema, store

jsonschema = pytest.importorskip("jsonschema")


def valid_events():
    f = fact()
    p = problem()
    a = attempt(p["id"])
    sid = store.new_id("S")
    vid = store.new_id("R")
    sp_id = store.new_id("R")
    cmp_id = store.new_id("R")
    return [
        f, p, a,
        ev("fact.retire", id=store.new_id("F"), reason="wrong"),
        ev("fact.link", from_id=f["id"], to_id=p["id"], edge_type="relates_to",
           note="shared root cause", weight=0.75),
        ev("fact.unlink", from_id=f["id"], to_id=p["id"], edge_type="relates_to",
           reason="superseded"),
        ev("problem.cite", problem=p["id"], note=""),
        ev("problem.close", problem=p["id"], reason="fixed"),
        ev("problem.merge", **{"from": p["id"], "into": problem()["id"]}),
        ev("attempt.observe", attempt=a["id"], judge="codex@b", evidence="log",
           fixed=["t1"], missed=[], passed=3, total=3),
        ev("sirke.open", sirke_id=sid, title="Fix contention", author="orch@a",
           summary="Start Spoke 0", slug="fix-contention", problem_id=p["id"],
           attempt_id=a["id"], depth=0, status="open", max_depth=3, budget=6),
        ev("sirke.verdict", id=vid, sirke_id=sid, parent_record_id=sid, status="no-go",
           depth=0, author="reviewer@b", summary="F1 still open", findings=["F1"],
           evidence=["pytest-log"], attempt_id=a["id"]),
        ev("sirke.spoke", id=sp_id, sirke_id=sid, parent_record_id=vid, kind="spoke",
           depth=1, axis="B", status="running", author="worker@c",
           summary="Try per-file lock", assumption="shared lock blocks readers",
           evidence=["commit-abc"]),
        ev("sirke.compare", id=cmp_id, sirke_id=sid, parent_record_id=vid, depth=1,
           status="closed", author="orch@a", summary="Spoke B passes",
           evidence=["ci-run-7"], scores={sp_id: {"failing": 0, "diff_lines": 18}}),
        ev("sirke.decide", id=store.new_id("R"), sirke_id=sid, parent_record_id=cmp_id,
           depth=1, status="winner", author="orch@a", summary="Accept spoke B",
           evidence=["ci-run-7"], winner_record_id=sp_id),
        ev("sirke.escalate", id=store.new_id("R"), sirke_id=sid, parent_record_id=sid,
           depth=2, status="escalated", author="orch@a", summary="Budget exhausted",
           evidence=["postmortem-1"], best_record_id=sp_id),
    ]


MUTATIONS = [
    lambda e: e.pop("account"),
    lambda e: e.update(account="Bad Account"),
    lambda e: e.update(extra_key=1),
    lambda e: e.update(v=2),
    lambda e: e.update(ts="2026-11-27 10:00:00"),
    lambda e: e.update(eid="no-prefix"),
    lambda e: e.update(host="Upper_Case"),
    lambda e: e.update(repo=""),
    lambda e: e.update(actor=7),
]
OP_MUTATIONS = {
    "attempt.observe": [lambda e: e.update(evidence=""), lambda e: e.update(passed=-1),
                        lambda e: e.update(total=True), lambda e: e.update(fixed="t1"),
                        lambda e: e.update(fixed=[""])],
    "attempt.add": [lambda e: e.update(backfilled="no"), lambda e: e.pop("author"),
                    lambda e: e.update(problem="P5")],
    "fact.put": [lambda e: e.update(type="feedback"), lambda e: e.pop("body"),
                 lambda e: e.update(source={"path": "x"})],
    "fact.link": [
        lambda e: e.update(edge_type="depends_on"),
        lambda e: e.update(from_id=store.new_id("A")),
        lambda e: e.update(weight=-0.5),
        lambda e: e.update(weight=True),
        lambda e: e.update(weight="1.0"),
        lambda e: e.pop("to_id"),
    ],
    "fact.unlink": [
        lambda e: e.update(edge_type="invalid"),
        lambda e: e.update(to_id="bad"),
        lambda e: e.pop("from_id"),
    ],
    "sirke.open": [
        lambda e: e.update(sirke_id=store.new_id("P")),
        lambda e: e.update(title="   "),
        lambda e: e.update(max_depth=4),
        lambda e: e.update(budget=0),
        lambda e: e.update(status="closed"),
    ],
    "sirke.verdict": [
        lambda e: e.update(status="winner"),
        lambda e: e.update(depth=4),
        lambda e: e.update(depth=True),
        lambda e: e.update(evidence=["   "]),
        lambda e: e.pop("findings"),
    ],
    "sirke.spoke": [
        lambda e: e.update(axis="G"),
        lambda e: e.update(depth=-1),
        lambda e: e.update(kind="verdict"),
        lambda e: e.update(status="escalated"),
    ],
    "sirke.compare": [
        lambda e: e.update(scores=[]),
        lambda e: e.update(evidence=[""]),
        lambda e: e.pop("scores"),
    ],
    "sirke.decide": [
        lambda e: e.update(status="no-go"),
        lambda e: e.update(winner_record_id=store.new_id("S")),
        lambda e: e.update(evidence=["  "]),
    ],
    "sirke.escalate": [
        lambda e: e.update(status="winner"),
        lambda e: e.update(best_record_id="bad"),
        lambda e: e.update(depth=5),
    ],
}


def cases():
    for event in valid_events():
        yield event
        for mutate in MUTATIONS + OP_MUTATIONS.get(event["op"], []):
            bad = copy.deepcopy(event)
            mutate(bad)
            yield bad


@pytest.mark.parametrize("event", list(cases()))
def test_matches_reference(event):
    reference = jsonschema.Draft202012Validator(schema.load(event["op"]))
    ours = not schema.errors(event, schema.load(event["op"]))
    assert ours == reference.is_valid(event)


def test_every_schema_is_a_valid_schema():
    for op in schema.ops():
        jsonschema.Draft202012Validator.check_schema(schema.load(op))


def test_valid_events_pass_and_counts():
    events = valid_events()
    assert {e["op"] for e in events} == set(schema.ops())
    total = list(cases())
    rejected = [e for e in total if schema.errors(e, schema.load(e["op"]))]
    assert len(rejected) == len(total) - len(events)


@pytest.mark.parametrize("bad_num", [float("nan"), float("inf"), float("-inf")])
def test_rfc8259_rejects_non_finite_numbers(bad_num):
    """schema.validate intentionally rejects NaN/Inf even where jsonschema accepts them."""
    f1, f2 = fact(), fact()
    link = ev("fact.link", from_id=f1["id"], to_id=f2["id"], edge_type="relates_to", weight=bad_num)
    with pytest.raises(schema.SchemaError):
        schema.validate(link)
    sid = store.new_id("S")
    cmp_ev = ev("sirke.compare", id=store.new_id("R"), sirke_id=sid, depth=1, author="orch@a",
                summary="Compare", evidence=["log"], scores={"sp": {"score": bad_num}})
    with pytest.raises(schema.SchemaError):
        schema.validate(cmp_ev)
    with pytest.raises(ValueError):
        store.encode(cmp_ev)

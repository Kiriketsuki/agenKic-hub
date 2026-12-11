"""The stdlib validator must agree with the reference jsonschema library."""

import copy

import pytest

from helpers import attempt, ev, fact, problem
from kimemory import schema, store

jsonschema = pytest.importorskip("jsonschema")


def valid_events():
    p = problem()
    a = attempt(p["id"])
    return [
        fact(), p, a,
        ev("fact.retire", id=store.new_id("F"), reason="wrong"),
        ev("problem.cite", problem=p["id"], note=""),
        ev("problem.close", problem=p["id"], reason="fixed"),
        ev("problem.merge", **{"from": p["id"], "into": problem()["id"]}),
        ev("attempt.observe", attempt=a["id"], judge="codex@b", evidence="log",
           fixed=["t1"], missed=[], passed=3, total=3),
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

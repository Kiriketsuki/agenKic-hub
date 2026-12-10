"""Event builders shared by the tests."""

from kimemory import store


def ev(op, **fields):
    return store.make_event(op, actor="tester", account="personal", repo="demo", **fields)


def problem(name="root cause"):
    return ev("problem.open", id=store.new_id("P"), name=name, opened_round="2026-11-27")


def attempt(pid, author="claude@a"):
    return ev("attempt.add", id=store.new_id("A"), problem=pid, author=author,
              round="r1", sample="", accepted=True, backfilled=False, what="edit",
              files=["x.py"], predicted=["t1"], domain="demo")


def fact(name="a fact"):
    return ev("fact.put", id=store.new_id("F"), type="project", name=name,
              description="d", body="body text")

"""Store writes, torn lines, rotation, fold rules and CLI refusals."""

import json

import pytest

from helpers import attempt, ev, fact, problem
from kimemory import cli, index, schema, store


def test_append_and_read_round_trip(root):
    events = [fact(), problem()]
    store.append(events, root)
    got, broken = store.read_events(root)
    assert broken == [] and {e["eid"] for e in got} == {e["eid"] for e in events}
    assert got == sorted(got, key=lambda e: (e["ts"], e["eid"]))


def test_invalid_event_is_refused_and_not_written(root):
    bad = fact()
    bad["type"] = "feedback"
    with pytest.raises(schema.SchemaError):
        store.append([fact(), bad], root)
    assert not (root / "events.jsonl").exists()


def test_torn_line_is_reported_and_does_not_join_next(root):
    store.append([fact()], root)
    with open(root / "events.jsonl", "ab") as handle:
        handle.write(b'{"v": 1, "eid": "torn')
    store.append([fact()], root)
    events, broken = store.read_events(root)
    assert len(events) == 2 and len(broken) == 1


def test_duplicate_lines_collapse(root):
    e = fact()
    store.append([e], root)
    store.append([e], root)
    assert len(store.read_events(root)[0]) == 1


def test_rotation_starts_new_segment_without_rename(root, monkeypatch):
    monkeypatch.setattr(store, "ROTATE_BYTES", 200)
    store.append([fact()], root)
    first = (root / "events.jsonl").read_bytes()
    store.append([fact()], root)
    store.append([fact()], root)
    assert (root / "events.jsonl").read_bytes() == first
    assert [p.name for p in store.segments(root)] == [
        "events.jsonl", "events-0002.jsonl", "events-0003.jsonl"]
    assert len(store.read_events(root)[0]) == 3


def test_fold_flags_self_judged_observation(root):
    p = problem()
    a = attempt(p["id"], author="claude@a")
    obs = ev("attempt.observe", attempt=a["id"], judge="Claude@A", evidence="log",
             fixed=[], missed=[], passed=0, total=0)
    store.append([p, a, obs], root)
    result = index.rebuild(root)
    assert any("judge equals author" in x for x in result["anomalies"])


def run(*argv):
    return cli.main(["--account", "personal", "--repo", "demo", *argv])


def test_cli_observe_refusals_and_pending(root, capsys):
    assert run("cite", "--new", "agent stops early") == 0
    pid = capsys.readouterr().out.strip()
    assert run("predict", pid, "--what", "gate", "--author", "claude@a") == 0
    aid = capsys.readouterr().out.strip()
    assert run("observe", aid, "--judge", "claude@a", "--evidence", "log") == 2
    assert run("observe", aid, "--judge", "codex@b", "--evidence", "  ") == 2
    assert run("pending") == 0
    assert "1 pending" in capsys.readouterr().out
    assert run("observe", aid, "--judge", "codex@b", "--evidence", "ci run 42",
               "--fixed", "t1", "--passed", "1", "--total", "1") == 0
    assert run("observe", aid, "--judge", "codex@c", "--evidence", "again") == 2
    capsys.readouterr()
    assert run("pending") == 0
    assert "0 pending" in capsys.readouterr().out


def test_backfilled_attempts_are_not_pending(root, capsys):
    p = problem()
    a = attempt(p["id"])
    a["backfilled"] = True
    store.append([p, a], root)
    assert run("pending") == 0
    assert "0 pending" in capsys.readouterr().out


def test_merge_keeps_history_and_alias_resolves(root, capsys):
    p1, p2 = problem("x"), problem("x")
    store.append([p1, p2, attempt(p1["id"]), attempt(p2["id"])], root)
    assert run("merge", "--identical") == 0
    assert "1 groups" in capsys.readouterr().out
    assert run("merge", p2["id"], p1["id"]) == 0
    capsys.readouterr()
    assert run("show", p2["id"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["id"] == p1["id"] and len(shown["attempts"]) == 2
    assert shown["aliases"] == [p2["id"]]


def test_search_ranks_matching_record_first(root, capsys):
    store.append([fact("deploy needs approval"), fact("unrelated note"),
                  problem("premature completion without verification")], root)
    assert run("search", "agent claimed done without verification") == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert "premature completion" in first

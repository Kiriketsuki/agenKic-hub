"""Store writes, torn lines, rotation, fold rules and CLI refusals."""

import json

import pytest

from helpers import attempt, ev, fact, problem
from kioku import cli, index, report, schema, scope, store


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
    assert any("is the author" in x for x in result["anomalies"])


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


@pytest.mark.parametrize("slug", ["work", "client-a", "team_1", "legacy-acct", "a", "a" * 32])
def test_arbitrary_valid_account_slugs(root, capsys, slug):
    assert scope.valid_account(slug)
    assert cli.main(["--account", slug, "--repo", "demo", "cite", "--new", f"issue for {slug}"]) == 0
    pid = capsys.readouterr().out.strip()
    assert pid
    assert cli.main(["--account", slug, "--repo", "demo", "read"]) == 0
    out = capsys.readouterr().out
    assert f"account={slug} repo=demo: 1 open problems" in out


@pytest.mark.parametrize("bad", ["", "-lead", "_lead", "Upper", "has space", "a" * 33, "work\n"])
def test_invalid_account_slug_rejected(root, capsys, bad):
    assert not scope.valid_account(bad)
    event = fact()
    event["account"] = bad
    with pytest.raises(schema.SchemaError):
        schema.validate(event)
    assert cli.main([f"--account={bad}", "--repo", "demo", "read"]) == cli.USAGE_EXIT
    assert "invalid account" in capsys.readouterr().err


def test_cli_all_scopes_read_and_full_flag(root, capsys):
    p_personal = problem("personal issue")
    p_work = problem("client issue")
    p_work["account"] = "client-a"
    p_work["repo"] = "other-repo"
    a_work = attempt(p_work["id"])
    a_work["account"] = "client-a"
    a_work["repo"] = "other-repo"
    store.append([p_personal, p_work, a_work], root)

    assert cli.main(["--account", "personal", "--repo", "demo", "read"]) == 0
    scoped = capsys.readouterr().out
    assert "personal issue" in scoped and "client issue" not in scoped

    assert cli.main(["--all-scopes", "read"]) == 0
    all_out = capsys.readouterr().out
    assert all_out.splitlines()[0].startswith(f"{report.MARKER} scope=all: 2 open problems, 1 pending attempts")
    assert "personal issue" in all_out and "client issue" in all_out


def test_cli_read_full_vs_truncated_hint(root, capsys):
    store.append([problem(f"long problem {i} " + "x" * 60) for i in range(250)], root)
    assert run("read") == 0
    truncated = capsys.readouterr().out
    assert len(truncated) <= report.MAX_CHARS
    assert truncated.splitlines()[-1].endswith("more open problems. Run `kioku read --full` to list all.")

    assert run("read", "--full") == 0
    full_out = capsys.readouterr().out
    assert len(full_out) > report.MAX_CHARS
    assert "Run `kioku read --full` to list all." not in full_out
    assert "long problem 249" in full_out


def test_legacy_env_fallbacks(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy-store"
    monkeypatch.delenv("KIOKU_DIR", raising=False)
    monkeypatch.setenv("KIMEMORY_DIR", str(legacy))
    assert store.store_dir() == legacy

    monkeypatch.delenv("KIOKU_HOST", raising=False)
    monkeypatch.setenv("SIM_HOST", "Legacy_Box")
    assert store.host() == "legacy-box"


def test_lock_modes_and_binary_append(root):
    from kioku.lock import lock_fd, unlock_fd

    path = root / store.LOCK_NAME
    with path.open("a") as first, path.open("rb") as second, path.open("r+b") as writer:
        for reader in (first, second):
            lock_fd(reader.fileno(), exclusive=False, blocking=False)
        with pytest.raises(BlockingIOError):
            lock_fd(writer.fileno(), exclusive=True, blocking=False)
        for reader in (first, second):
            unlock_fd(reader.fileno())
        lock_fd(writer.fileno(), exclusive=True, blocking=False)
        unlock_fd(writer.fileno())
    event = fact()
    assert store.append([event], root).read_bytes() == store.encode(event)


def test_predict_registers_and_reuses_scoped_slug(root, capsys):
    assert run("predict", "write-lock", "--what", "serialize") == 0
    output = capsys.readouterr()
    events, _ = store.read_events(root)
    by_op = {event["op"]: event for event in events}
    opened, added = by_op["problem.open"], by_op["attempt.add"]
    pid = opened["id"]
    assert opened["name"] == opened["slug"] == "write-lock"
    assert added["problem"] == pid and ".A-" in added["id"]
    assert output.out == f"{added['id']}\n"
    assert output.err == f"kioku: opened {pid} for write-lock\n"

    assert run("predict", " WRITE-LOCK ", "--what", "retry") == 0
    assert not capsys.readouterr().err
    assert run("--repo", "other", "predict", "write-lock", "--what", "wait") == 0
    events, _ = store.read_events(root)
    attempts = {e["what"]: e["problem"] for e in events if e["op"] == "attempt.add"}
    assert attempts["retry"] == pid
    assert attempts["wait"] != pid
    result = index.rebuild(root)
    assert result["broken"] == result["anomalies"] == []
    assert (result["problems"], result["attempts"]) == (2, 3)


def test_predict_new_batches_both_events(root, capsys, monkeypatch):
    batches = []
    append = store.append

    def record(events):
        batches.append(events)
        append(events)

    monkeypatch.setattr(store, "append", record)
    assert run("predict", "--new", "Lock contention", "--what", "wait") == 0
    [batch] = batches
    opened, added = batch
    assert [opened["op"], added["op"]] == ["problem.open", "attempt.add"]
    assert opened["name"] == "Lock contention" and added["problem"] == opened["id"]
    output = capsys.readouterr()
    assert output.err == f"kioku: opened {opened['id']}\n"
    assert output.out == f"{added['id']}\n"
    assert run("predict", "lock contention", "--what", "retry") == 0
    assert batches[1][0]["problem"] == opened["id"]


def test_predict_rejects_invalid_targets_without_writes(root, capsys):
    f, p = fact(), problem()
    store.append([f, p], root)
    for ident in ("host.P-typo", "Other-Host.a-123", f["id"]):
        assert run("predict", ident, "--what", "wait") == 2
        error = capsys.readouterr().err
        assert all(word in error for word in ("kioku read", "slug", "--new"))
    for args in ((), ("  ",), ("--new", " "), (p["id"], "--new", "duplicate")):
        assert run("predict", *args, "--what", "wait") == 2
    assert len(store.read_events(root)[0]) == 2


def test_cite_resolves_slug_with_distinct_name(root, capsys):
    assert run("predict", "lock", "--new", "Slow writes", "--what", "wait") == 0
    capsys.readouterr()
    assert run("cite", "LOCK") == 0
    events, _ = store.read_events(root)
    by_op = {event["op"]: event for event in events}
    pid = by_op["problem.open"]["id"]
    assert by_op["problem.cite"]["problem"] == pid
    assert capsys.readouterr().out == f"{pid}  Slow writes\n"
    assert run("cite", "missing") == 2
    assert 'kioku cite --new "<cause>"' in capsys.readouterr().err


def test_predict_skips_closed_and_foreign_matches(root):
    closed = problem("timeout")
    foreign = problem("timeout")
    foreign["account"] = "client-a"
    store.append([closed, foreign, ev("problem.close", problem=closed["id"], reason="fixed")], root)
    assert run("predict", "timeout", "--what", "retry") == 0
    events, _ = store.read_events(root)
    [added] = [e for e in events if e["op"] == "attempt.add"]
    assert added["problem"] not in (closed["id"], foreign["id"])

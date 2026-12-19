"""Exercise recall against synthetic event logs and temporary indexes."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import pytest
from helpers import attempt, ev, fact, problem
from kioku import cli, index, schema, store

CLI = Path(__file__).resolve().parents[1] / "bin" / "kioku"
SCOPE = ["--account", "personal", "--repo", "demo"]


def observe(a: dict, **changes: object) -> dict:
    return (
        ev(
            "attempt.observe",
            attempt=a["id"],
            judge="reviewer",
            evidence="test log",
            fixed=["startup"],
            missed=["timeout"],
            passed=1,
            total=2,
        )
        | changes
    )


def run(*args: str) -> int:
    return cli.main([*SCOPE, *args])


def brief(capsys: pytest.CaptureFixture, *args: str) -> str:
    assert run("brief", *args) == 0
    captured = capsys.readouterr()
    assert not captured.err
    return captured.out


def test_v3_rebuild_replays_legacy_segments(root: Path) -> None:
    p = problem()
    a = attempt(p["id"])
    store.append([p], root)
    (root / "events-0002.jsonl").write_bytes(store.encode(a) + store.encode(observe(a)))
    with closing(sqlite3.connect(index.db_path(root))) as con:
        con.executescript("""
            CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO meta VALUES ('version', '3');
            CREATE TABLE attempts(id TEXT PRIMARY KEY, problem TEXT, files TEXT);
        """)
    with closing(index.open_index(root)) as con:
        assert dict(con.execute("SELECT * FROM meta"))["version"] == index.STATE_VERSION
        assert dict(con.execute("SELECT * FROM meta"))["broken"] == "[]"
        assert not con.execute("SELECT * FROM anomalies").fetchall()
        assert tuple(con.execute("SELECT axis, assumption FROM attempts").fetchone()) == ("", "")
        assert tuple(con.execute("SELECT * FROM attempt_files").fetchone()) == (a["id"], "x.py")
        assert con.execute("PRAGMA index_info(attempt_files_path)").fetchone()["name"] == "path"
        assert cli.search(con, "timeout", "personal", "demo")[0]["id"] == p["id"]
    assert index.update(root) == "fresh"


def test_first_open_replaces_shared_search_index(root: Path) -> None:
    p = problem()
    store.append([p, dict(attempt(p["id"]), assumption="singleton")], root)
    with closing(index.open_index(root)) as con:
        con.executescript("""
            DROP TABLE attempts_fts;
            DROP TABLE records_fts;
            CREATE VIRTUAL TABLE records_fts USING fts5(name, description, body, attempts);
        """)
    with closing(index.open_index(root)) as con:
        assert cli.search(con, "singleton", "personal", "demo")[0]["id"] == p["id"]
        assert not con.execute("SELECT * FROM anomalies").fetchall()


def test_circle_schema() -> None:
    a = attempt(problem()["id"])
    for axis in [*"ABCDEF", ""]:
        schema.validate(dict(a, axis=axis, assumption=""))
    for bad in [{"axis": "G"}, {"axis": "AB"}, {"assumption": 1}]:
        with pytest.raises(schema.SchemaError):
            schema.validate(a | bad)


def test_predict_and_judge_gate(root: Path, capsys: pytest.CaptureFixture) -> None:
    p = problem()
    store.append([p], root)
    assert (
        run(
            "predict",
            p["id"],
            "--what",
            "retry",
            "--files",
            "a.py,b.py",
            "--axis",
            "B",
            "--assumption",
            "one writer",
            "--author",
            "builder@a",
        )
        == 0
    )
    aid = capsys.readouterr().out.strip()
    a = store.read_events(root)[0][-1]
    assert (a["id"], a["axis"], a["assumption"]) == (aid, "B", "one writer")
    for judge, evidence in [("Builder@b", "log"), ("other", " \u200b")]:
        assert run("observe", aid, "--judge", judge, "--evidence", evidence) == 2
        assert "refused" in capsys.readouterr().err
    assert len(store.read_events(root)[0]) == 2
    store.append([observe(a, judge="builder", fixed=["untrusted"])], root)
    assert not brief(capsys, "--query", "untrusted")
    assert not brief(capsys, "--query", "writer", "--failed-only")
    assert "axes=B" in brief(capsys, "--query", "writer")
    assert (
        run(
            "observe",
            aid,
            "--judge",
            "other",
            "--evidence",
            "log",
            "--missed",
            "collision",
            "--fixed",
            "restart",
        )
        == 0
    )
    capsys.readouterr()
    out = brief(capsys, "--files", "b.py", "--query", "collision", "--failed-only")
    for part in (p["id"], "B", "one writer", "collision", "restart"):
        assert part in out
    assert "untrusted" not in out


def test_incremental_observation_refreshes_canonical_problem(root: Path) -> None:
    old, new = problem("old"), problem("canonical")
    store.append([old, new, ev("problem.merge", **{"from": old["id"], "into": new["id"]})], root)
    assert index.update(root) == "full"
    a = dict(attempt(old["id"]), files=["a", "b", "a"], assumption="singleton", axis="F")
    store.append([a], root)
    assert index.update(root) == "incremental"
    with closing(index.connect(root)) as con:
        original = con.execute("SELECT rowid FROM attempts").fetchone()[0]
    store.append([observe(a)], root)
    assert index.update(root) == "incremental"

    with closing(index.connect(root)) as con:
        assert con.execute("SELECT rowid FROM attempts").fetchone()[0] == original

    def snapshot() -> tuple:
        with closing(index.connect(root)) as con:
            for term in ("singleton", "timeout", "startup", "edit"):
                assert [r["id"] for r in cli.search(con, term, "personal", "demo")] == [new["id"]]
            assert [r[0] for r in con.execute("SELECT path FROM attempt_files ORDER BY path")] == [
                "a",
                "b",
            ]
            assert con.execute("SELECT count(*) FROM attempts_fts").fetchone()[0] == 1
            rows = con.execute("""
                SELECT a.id, f.what, f.assumption, f.missed, f.fixed
                FROM attempts a JOIN attempts_fts f ON f.rowid = a.rowid""")
            return index.content_hash(con), list(rows)

    before = snapshot()
    assert index.rebuild(root)["anomalies"] == []
    assert snapshot() == before


@pytest.mark.parametrize("term", ["alternatequeue", "otherflag", "restart"])
def test_only_eligible_attempt_text_matches_shared_problem(
    root: Path, capsys: pytest.CaptureFixture, term: str
) -> None:
    p = dict(problem("contention"), repo="*")
    failed = dict(attempt(p["id"]), assumption="blocking")
    elsewhere = dict(attempt(p["id"]), repo="elsewhere", assumption="alternatequeue")
    company = dict(attempt(p["id"]), account="company", assumption="otherflag")
    success = attempt(p["id"])
    store.append(
        [
            p,
            failed,
            observe(failed),
            elsewhere,
            company,
            success,
            observe(success, fixed=["restart"], missed=[], passed=2),
        ],
        root,
    )

    if term == "restart":
        assert p["id"] in brief(capsys, "--query", term)
        assert not brief(capsys, "--query", term, "--failed-only")
    else:
        assert not brief(capsys, "--query", term)
        assert run("search", term) == 0
        assert p["id"] not in capsys.readouterr().out
        for args in [("search", term), ("brief", "--query", term)]:
            assert run("--all-scopes", *args) == 0
            assert p["id"] in capsys.readouterr().out

    out = brief(capsys, "--query", "contention", "--failed-only")
    assert p["id"] in out and "blocking" in out and "restart" not in out


def test_repeated_text_matches_count_as_one_signal(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    both, text = problem("timeout"), problem("timeout")
    a = dict(attempt(both["id"]), files=["target.py"])
    events = [both, a, text] + [dict(attempt(text["id"]), what="timeout") for _ in range(4)]
    store.append(events, root)
    out = brief(capsys, "--files", "target.py", "--query", "timeout")
    assert both["id"] in out.splitlines()[0] and out.count(text["id"]) == 1
    assert run("search", "timeout") == 0
    assert capsys.readouterr().out.count(text["id"]) == 1


def test_files_text_scope_and_ranking(root: Path, capsys: pytest.CaptureFixture) -> None:
    both, path, text, unrelated = problem("deadlock"), problem(), problem("deadlock"), problem()
    other = dict(problem("deadlock"), account="other")
    foreign = dict(problem("deadlock"), repo="other")
    shared = dict(problem("deadlock"), repo="*")
    events = [fact("deadlock")]
    for p, file in [
        (both, "src_%/a.py"),
        (path, "src_%/b.py"),
        (text, "z.py"),
        (unrelated, "srcxx/c.py"),
        (other, "src_%/a.py"),
        (foreign, "src_%/a.py"),
        (shared, "global.py"),
    ]:
        events += [p, dict(attempt(p["id"]), files=[file], account=p["account"], repo=p["repo"])]
    store.append(events, root)
    out = brief(capsys, "--files", "src_%/a.py")
    assert both["id"] in out and path["id"] not in out
    out = brief(capsys, "--files", "none,src_%/", "--query", 'deadlock " -*')
    assert both["id"] in out.splitlines()[0]
    for p in (path, text, shared):
        assert p["id"] in out
    for p in (unrelated, other, foreign, events[0]):
        assert p["id"] not in out
    assert run("--all-scopes", "brief", "--files", "src_%") == 0
    out = capsys.readouterr().out
    assert other["id"] in out and foreign["id"] in out


def test_bm25_and_failed_filter_before_limit(root: Path, capsys: pytest.CaptureFixture) -> None:
    p, q = problem("lock lock lock"), problem("lock")
    a, b, pending = attempt(p["id"]), attempt(q["id"]), attempt(q["id"])
    store.append(
        [
            p,
            q,
            a,
            b,
            pending,
            observe(a, missed=[], passed=2, fixed=["green"]),
            observe(b, missed=[]),
            problem("other"),
        ],
        root,
    )
    assert p["id"] in brief(capsys, "--query", "lock", "--limit", "1")
    out = brief(capsys, "--query", "lock", "--failed-only", "--limit", "1")
    assert q["id"] in out and "green" not in out


def test_line_cap_and_grouping(root: Path, capsys: pytest.CaptureFixture) -> None:
    events = []
    for _ in range(30):
        p = problem("line\n" * 40)
        a = dict(attempt(p["id"]), axis="A", assumption="one\nwriter")
        b = dict(attempt(p["id"]), axis="D", assumption="pending idea")
        events += [p, a, b, observe(a, missed=["multi\nline"])]
    store.append(events, root)
    out = brief(capsys)
    assert out.count(".P-") == 5 and "one writer" in out and "multi line" in out
    assert "axes=D, A" in out and "pending idea" not in out
    filtered = brief(capsys, "--failed-only")
    assert "axes=A" in filtered and "axes=D" not in filtered
    assert len(brief(capsys, "--limit", "100").splitlines()) == 25


def process(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(CLI),
            *SCOPE,
            "brief",
            "--files",
            "src/target.py",
            "--query",
            "timeout lock",
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "KIOKU_DIR": str(root)},
        timeout=3,
        check=True,
    )


@pytest.mark.parametrize("reason", ["missing", "writer", "index", "sqlite", "unreadable"])
def test_fail_open(root: Path, reason: str) -> None:
    if reason == "missing":
        root.rmdir()
        result = process(root)
        assert not root.exists()
    elif reason == "writer":
        with store.locked(root):
            result = process(root)
    elif reason == "index":
        with index._IndexLock(root, 0):
            result = process(root)
    elif reason == "sqlite":
        index.update(root)
        with closing(index.connect(root)) as con:
            con.execute("BEGIN EXCLUSIVE")
            result = process(root)
    else:
        (root / "events.jsonl").mkdir()
        result = process(root)
    assert not result.stdout and len(result.stderr.splitlines()) == 1
    assert "kioku" in result.stderr and "Traceback" not in result.stderr


def test_directory_read_error_does_not_replace_index(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    store.append([problem()], root)
    index.update(root)
    original = index.db_path(root).read_bytes()
    scandir = os.scandir

    def deny(path: Path) -> object:
        if path == root:
            raise PermissionError
        return scandir(path)

    with monkeypatch.context() as patch:
        patch.setattr(os, "scandir", deny)
        assert run("brief") == 0
    captured = capsys.readouterr()
    assert not captured.out and len(captured.err.splitlines()) == 1
    assert index.db_path(root).read_bytes() == original


def test_brief_benchmark(root: Path) -> None:
    events = []
    for i in range(1000):
        p = problem(f"lock contention {i}")
        file = "src/target.py" if i % 50 == 0 else f"src/file{i}.py"
        a = dict(attempt(p["id"]), files=[file], axis="B", assumption="single writer")
        events += [p, a, observe(a)]
    store.append(events, root)
    with closing(index.open_index(root)) as con:
        assert con.execute("SELECT count(*) FROM attempts").fetchone()[0] == 1000
        options = {"files": ["src/target.py"], "query": "timeout lock"}
        digest = cli.brief(con, "personal", "demo", **options)
        assert digest.count(".P-") == 5
        times = []
        for _ in range(30):
            start = perf_counter_ns()
            actual = cli.brief(con, "personal", "demo", **options)
            times.append((perf_counter_ns() - start) / 1e6)
            assert actual == digest
    warm = median(times)
    wall = []
    for _ in range(5):
        start = perf_counter_ns()
        result = process(root)
        wall.append((perf_counter_ns() - start) / 1e6)
        assert result.stdout.strip() == digest and not result.stderr
    print(f"1000 attempts, median warm query {warm:.3f} ms, full CLI {median(wall):.3f} ms")
    assert warm < 5

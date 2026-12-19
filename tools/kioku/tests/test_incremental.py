"""The incremental index must equal a full rebuild, and stay fast."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from helpers import attempt, ev, fact, problem
from kioku import index, report, store

HOOK = Path(__file__).resolve().parents[1] / "bin" / "kioku-hook"


def batch(n, tag):
    out = []
    for i in range(n):
        p = problem(f"{tag} problem {i}")
        out += [p, attempt(p["id"]), fact(f"{tag} fact {i}")]
    return out


def current_hash(root):
    con = index.open_index(root)
    try:
        return index.content_hash(con)
    finally:
        con.close()


def test_incremental_equals_full(root):
    modes = []
    for k in range(5):
        store.append(batch(20, f"b{k}"), root)
        modes.append(index.update(root))
    assert modes == ["full"] + ["incremental"] * 4
    assert index.update(root) == "fresh"
    assert current_hash(root) == index.rebuild(root)["hash"]


def test_rotation_reads_new_segment_without_full_rebuild(root, monkeypatch):
    monkeypatch.setattr(store, "ROTATE_BYTES", 2000)
    store.append(batch(5, "a"), root)
    index.update(root)
    store.append(batch(5, "b"), root)
    assert len(store.segments(root)) == 2
    assert index.update(root) == "incremental"
    assert current_hash(root) == index.rebuild(root)["hash"]


def test_line_inserted_before_offset_forces_full(root):
    store.append(batch(3, "a"), root)
    index.update(root)
    seg = root / "events.jsonl"
    lines = seg.read_bytes().splitlines(keepends=True)
    extra = store.encode(fact("merged in"))
    seg.write_bytes(lines[0] + extra + b"".join(lines[1:]))
    assert index.update(root) == "full"
    assert current_hash(root) == index.rebuild(root)["hash"]


def test_partial_last_line_waits_for_its_newline(root):
    store.append(batch(2, "a"), root)
    index.update(root)
    line = store.encode(fact("late"))
    with open(root / "events.jsonl", "ab") as handle:
        handle.write(line[:20])
    index.update(root)
    with open(root / "events.jsonl", "ab") as handle:
        handle.write(line[20:])
    index.update(root)
    con = index.open_index(root)
    names = [r[0] for r in con.execute("SELECT name FROM records")]
    assert "late" in names
    assert json.loads(con.execute("SELECT value FROM meta WHERE key='broken'").fetchone()[0]) == []


def _write_many(root, count):
    events = []
    for i in range(count // 3):
        p = problem(f"load problem {i} " + "y" * 200)
        events += [p, attempt(p["id"]), fact(f"load fact {i} " + "z" * 200)]
    for start in range(0, len(events), 5000):
        store.append(events[start:start + 5000], root)


def _hook(root, timeout=8):
    env = {**os.environ, "KIOKU_REPO": "demo", "KIOKU_DIR": str(root), "KIOKU_NO_FETCH": "1"}
    started = time.monotonic()
    done = subprocess.run([sys.executable, str(HOOK.with_suffix(".py"))], input=json.dumps({"cwd": str(root)}),
                          text=True, capture_output=True, env=env, timeout=timeout + 5)
    return done, time.monotonic() - started


def _is_fresh(root):
    """Check without the index lock, so the background update keeps running."""
    con = index._open_saved(root)
    if con is None:
        return False
    try:
        return index._pending(root, index._segment_rows(con)) == 0
    except index.NeedFull:
        return False
    finally:
        con.close()


def test_hook_at_50k_events_prints_within_timeout(root):
    store.append(batch(5, "seed"), root)
    index.update(root)
    _write_many(root, 50_000)
    assert sum(p.stat().st_size for p in store.segments(root)) > 15 * 1024 * 1024
    done, took = _hook(root)
    assert report.MARKER in done.stdout and "index stale" in done.stdout
    assert took < 8
    deadline = time.monotonic() + 120
    while not _is_fresh(root):
        assert time.monotonic() < deadline, "background update did not finish"
        time.sleep(0.5)
    done, took = _hook(root)
    assert report.MARKER in done.stdout and "stale" not in done.stdout and took < 8
    assert "16671 open problems" in done.stdout.splitlines()[0]


def _git(cwd, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "-C", str(cwd), *args], check=True, env=env, capture_output=True)


def test_incremental_after_union_merge_pull_equals_rebuild(tmp_path):
    """Clone B closes P1. Clone A merges P1 into P2, indexes, then pulls B."""
    origin, a, b = tmp_path / "origin.git", tmp_path / "a", tmp_path / "b"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(a))
    (a / ".gitattributes").write_text("events*.jsonl merge=union\n")
    (a / ".gitignore").write_text("kioku.db\nkioku.db-*\n.kioku.lock\n")
    p1, p2 = problem("first"), problem("second")
    store.append([p1, p2, attempt(p1["id"])], a)
    _git(a, "add", "-A")
    _git(a, "commit", "-q", "-m", "base")
    _git(a, "push", "-q", "-u", "origin", "main")
    _git(tmp_path, "clone", "-q", str(origin), str(b))
    store.append([ev("problem.close", problem=p1["id"], reason="fixed on b")], b)
    store.append([ev("problem.cite", problem=p1["id"], note="cite on b")], b)
    _git(b, "commit", "-q", "-am", "close on b")
    _git(b, "push", "-q")
    store.append([ev("problem.merge", **{"from": p1["id"], "into": p2["id"]})], a)
    _git(a, "commit", "-q", "-am", "merge on a")
    index.update(a)
    _git(a, "pull", "-q", "--no-rebase", "--no-edit")
    index.update(a)
    con = index.connect(a)
    incremental = index.content_hash(con)
    status = con.execute("SELECT status FROM records WHERE id = ?", (p2["id"],)).fetchone()[0]
    con.close()
    assert incremental == index.rebuild(a)["hash"]
    assert status == "open"


def test_older_event_appended_in_place_forces_full(root):
    p1, p2 = problem("first"), problem("second")
    store.append([p1, p2], root)
    close = ev("problem.close", problem=p1["id"], reason="old close")
    store.append([ev("problem.merge", **{"from": p1["id"], "into": p2["id"]})], root)
    index.update(root)
    with open(root / "events.jsonl", "ab") as handle:  # same inode, older event
        handle.write(store.encode(close))
    assert index.update(root) == "full"
    assert current_hash(root) == index.rebuild(root)["hash"]


def test_monotonic_ts_under_frozen_clock(root, monkeypatch):
    fixed_ns = time.time_ns()
    monkeypatch.setattr(store, "_last_ts_us", 0)
    monkeypatch.setattr(store.time, "time_ns", lambda: fixed_ns)

    stamps = [store.now_ts() for _ in range(50)]
    assert all(a < b for a, b in zip(stamps, stamps[1:]))

    p1, p2 = problem("first"), problem("second")
    store.append([p1, p2], root)
    assert index.update(root) == "full"

    store.append([fact("inc-1")], root)
    assert index.update(root) == "incremental"
    store.append([fact("inc-2")], root)
    assert index.update(root) == "incremental"

    close = ev("problem.close", problem=p1["id"], reason="old close")
    store.append([ev("problem.merge", **{"from": p1["id"], "into": p2["id"]})], root)
    index.update(root)
    with open(root / "events.jsonl", "ab") as handle:
        handle.write(store.encode(close))
    assert index.update(root) == "full"
    assert current_hash(root) == index.rebuild(root)["hash"]
    con = index.open_index(root)
    try:
        status = con.execute("SELECT status FROM records WHERE id = ?", (p2["id"],)).fetchone()[0]
    finally:
        con.close()
    assert status == "open"


def test_replaced_file_forces_full(root):
    store.append(batch(3, "a"), root)
    index.update(root)
    seg = root / "events.jsonl"
    data = seg.read_bytes() + store.encode(fact("new inode"))
    tmp = root / "events.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, seg)
    assert index.update(root) == "full"


def _one_event_cost(root, total):
    _write_many(root, total)
    index.update(root, force_full=True)
    times = []
    for i in range(5):
        store.append([fact(f"probe {i}")], root)
        started = time.monotonic()
        assert index.update(root) == "incremental"
        times.append(time.monotonic() - started)
    return sorted(times)[2]


def test_one_event_update_cost_does_not_grow_with_store(tmp_path, monkeypatch):
    monkeypatch.setenv("KIOKU_HOST", "test-host")
    small, large = tmp_path / "small", tmp_path / "large"
    small.mkdir()
    large.mkdir()
    cost_small = _one_event_cost(small, 50_000)
    cost_large = _one_event_cost(large, 200_000)
    print(f"one-event update: 50k {cost_small:.3f}s, 200k {cost_large:.3f}s")
    assert cost_large < 2 * max(cost_small, 0.05)

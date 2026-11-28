"""The incremental index must equal a full rebuild, and stay fast."""

import json
import os
import subprocess
import time
from pathlib import Path

from helpers import attempt, ev, fact, problem
from kimemory import index, report, store

HOOK = Path(__file__).resolve().parents[1] / "bin" / "sim-hook"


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
    env = {**os.environ, "SIM_REPO": "demo", "KIMEMORY_DIR": str(root), "SIM_NO_FETCH": "1"}
    started = time.monotonic()
    done = subprocess.run(["bash", str(HOOK)], input=json.dumps({"cwd": str(root)}),
                          text=True, capture_output=True, env=env, timeout=timeout + 5)
    return done, time.monotonic() - started


def test_hook_at_50k_events_prints_within_timeout(root):
    store.append(batch(5, "seed"), root)
    index.update(root)
    _write_many(root, 50_000)
    assert sum(p.stat().st_size for p in store.segments(root)) > 15 * 1024 * 1024
    done, took = _hook(root)
    assert report.MARKER in done.stdout and "index stale" in done.stdout
    assert took < 8
    deadline = time.monotonic() + 120
    while index.plan(root, index._load_saved(root))[0] != "fresh":
        assert time.monotonic() < deadline, "background update did not finish"
        time.sleep(0.5)
    done, took = _hook(root)
    assert report.MARKER in done.stdout and "stale" not in done.stdout and took < 8
    assert "16671 open problems" in done.stdout.splitlines()[0]

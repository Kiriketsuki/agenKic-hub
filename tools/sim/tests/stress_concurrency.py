#!/usr/bin/env python3
"""Stress the flock writer: W writer processes x N events x R runs.

Each run starts W separate processes on one fresh store. Each process appends
N events, one append call per event. The check then reads the raw segment
bytes: every line must parse and pass its schema, and the store must hold
exactly W x N distinct events. Usage: stress_concurrency.py [W N R]
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))

from kimemory import schema, store  # noqa: E402

WRITER = """
import sys
sys.path.insert(0, sys.argv[1])
from kimemory import store
for i in range(int(sys.argv[2])):
    e = store.make_event("fact.put", actor="w" + sys.argv[3], account="personal",
                         repo="stress", id=store.new_id("F"), type="project",
                         name=f"writer {sys.argv[3]} event {i}", body="x" * (i % 400))
    store.append([e])
"""


def one_run(writers: int, count: int, base: Path) -> tuple[bool, str]:
    root = Path(tempfile.mkdtemp(prefix="run-", dir=base))
    env = {**os.environ, "KIMEMORY_DIR": str(root)}
    procs = [subprocess.Popen([sys.executable, "-I", "-c", WRITER, str(LIB), str(count), str(w)],
                              env=env) for w in range(writers)]
    codes = [p.wait() for p in procs]
    lines = bad = 0
    eids = set()
    for seg in store.segments(root):
        for raw in seg.read_bytes().split(b"\n"):
            if not raw:
                continue
            lines += 1
            try:
                event = json.loads(raw)
                schema.validate(event)
                eids.add(event["eid"])
            except (ValueError, schema.SchemaError):
                bad += 1
    expected = writers * count
    ok = codes == [0] * writers and bad == 0 and lines == expected and len(eids) == expected
    return ok, f"lines={lines} distinct={len(eids)} broken={bad} lost={expected - len(eids)}"


def main() -> int:
    writers, count, runs = (int(x) for x in (sys.argv[1:] or ["8", "500", "20"]))
    base = Path(tempfile.mkdtemp(prefix="kimemory-stress-"))
    passed = 0
    for run in range(1, runs + 1):
        ok, detail = one_run(writers, count, base)
        passed += ok
        print(f"run {run:2}: {'PASS' if ok else 'FAIL'} {detail}", flush=True)
    print(f"{passed}/{runs} runs pass ({writers} writers x {count} events)")
    return 0 if passed == runs else 1


if __name__ == "__main__":
    sys.exit(main())

"""Append-only event log for kioku.

The git truth is a set of JSONL segments: events.jsonl, then events-0002.jsonl
and so on. Git merges them with the union driver. A writer never renames or
rewrites a segment, because a rename in one clone and an append in the other
would defeat the union merge. When the newest segment reaches the size limit,
the writer starts the next segment.

Every write takes an exclusive lock on a gitignored lock file, validates each
event against its schema, and appends all lines with one write call.
"""

import json
import os
import re
import secrets
import socket
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import schema
from .lock import lock_fd, unlock_fd

ROTATE_BYTES = int(
    os.environ.get("KIOKU_ROTATE_BYTES")
    or os.environ.get("SIM_ROTATE_BYTES")
    or str(50 * 1024 * 1024)
)
LOCK_NAME = ".kioku.lock"
SEGMENT_RE = re.compile(r"^events(?:-(\d{4}))?\.jsonl$")
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_ts_lock = threading.Lock()
_last_ts_us = 0


def store_dir() -> Path:
    env = os.environ.get("KIOKU_DIR") or os.environ.get("KIMEMORY_DIR")
    path = Path(env) if env else Path.home() / "dev/Personal/kioku"
    return path.expanduser()


def host() -> str:
    """Return the machine prefix for IDs, for example dev-laptop."""
    name = (
        os.environ.get("KIOKU_HOST")
        or os.environ.get("SIM_HOST")
        or socket.gethostname().split(".")[0]
    )
    clean = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return clean or "unknown-host"


def _b32(value: int, width: int) -> str:
    chars = []
    for _ in range(width):
        chars.append(CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def new_id(letter: str) -> str:
    """Return a sortable ID: host, kind letter, 10 time chars, 6 random chars."""
    stamp = _b32(time.time_ns() // 1_000_000, 10)
    return f"{host()}.{letter}-{stamp}{_b32(secrets.randbits(30), 6)}"


def now_ts() -> str:
    """Return a strictly increasing UTC timestamp within this process."""
    global _last_ts_us
    with _ts_lock:
        current = time.time_ns() // 1_000
        _last_ts_us = current if current > _last_ts_us else _last_ts_us + 1
        us = _last_ts_us
    return (EPOCH + timedelta(microseconds=us)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def make_event(op: str, *, actor: str, account: str, repo: str, **fields) -> dict:
    return {
        "v": 1,
        "eid": new_id("E"),
        "ts": now_ts(),
        "host": host(),
        "op": op,
        "actor": actor,
        "account": account,
        "repo": repo,
        **fields,
    }


def segments(root: Path | None = None) -> list[Path]:
    """Return the segment files in write order."""
    root = root or store_dir()
    found = []
    for path in root.glob("events*.jsonl"):
        match = SEGMENT_RE.match(path.name)
        if match:
            found.append((int(match.group(1) or 1), path))
    return [path for _, path in sorted(found)]


def _target_segment(root: Path) -> Path:
    existing = segments(root)
    if not existing:
        return root / "events.jsonl"
    last = existing[-1]
    if last.stat().st_size < ROTATE_BYTES:
        return last
    number = int(SEGMENT_RE.match(last.name).group(1) or 1) + 1
    return root / f"events-{number:04d}.jsonl"


@contextmanager
def locked(root: Path | None = None):
    root = root or store_dir()
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        lock_fd(fd, exclusive=True, blocking=True)
        try:
            yield root
        finally:
            unlock_fd(fd)
    finally:
        os.close(fd)


def encode(event: dict) -> bytes:
    return (json.dumps(event, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def append(events: list[dict], root: Path | None = None) -> Path:
    """Validate and append events. Return the segment that took them."""
    for event in events:
        schema.validate(event)
    data = b"".join(encode(e) for e in events)
    with locked(root) as base:
        target = _target_segment(base)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
        fd = os.open(target, flags, 0o644)
        try:
            if _missing_newline(target):
                # A torn last line must not join the next record.
                data = b"\n" + data
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
        finally:
            os.close(fd)
    return target


def _missing_newline(path: Path) -> bool:
    size = path.stat().st_size
    if size == 0:
        return False
    with open(path, "rb") as handle:
        handle.seek(size - 1)
        return handle.read(1) != b"\n"


def parse_lines(data: bytes, name: str, first_line: int = 1) -> tuple[list[dict], list[str]]:
    """Parse complete JSONL lines. Return (events, broken).

    Broken lists each line that does not parse or fails its schema, as
    'segment:line: reason'.
    """
    events, broken = [], []
    for number, raw in enumerate(data.split(b"\n"), first_line):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw.decode("utf-8"))
            schema.validate(event)
        except (ValueError, schema.SchemaError) as error:
            broken.append(f"{name}:{number}: {str(error)[:200]}")
            continue
        events.append(event)
    return events, broken


def read_tail(path: Path, offset: int) -> tuple[bytes, int]:
    """Return the complete lines after offset, and the offset after them.

    A last line with no newline is not complete. It stays for the next read.
    """
    with open(path, "rb") as handle:
        handle.seek(offset)
        data = handle.read()
    cut = data.rfind(b"\n") + 1
    return data[:cut], offset + cut


def read_events(root: Path | None = None) -> tuple[list[dict], list[str]]:
    """Return (events, broken) across all segments, in (ts, eid) order.

    Duplicate event IDs collapse to one event.
    """
    events: dict[str, dict] = {}
    broken: list[str] = []
    for seg in segments(root):
        data = seg.read_bytes()
        found, bad = parse_lines(data, seg.name)
        broken += bad
        for event in found:
            events.setdefault(event["eid"], event)
    ordered = sorted(events.values(), key=lambda e: (e["ts"], e["eid"]))
    return ordered, broken


def signature(root: Path | None = None) -> str:
    """Return a cheap change marker for the segment files."""
    parts = [f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}" for p in segments(root)]
    return "|".join(parts)

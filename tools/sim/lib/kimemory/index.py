"""Gitignored SQLite index with FTS5 search, kept in step with the event log.

The index is a cache of the folded state. Three gitignored files hold it:

| File | Role |
|:---|:---|
| kimemory.db | SQLite tables and the FTS5 table that the CLI reads |
| kimemory.db-state | Pickled fold State plus, per segment, the bytes read so far |
| kimemory.db-lock | flock that one index writer holds at a time |

update() reads only the bytes that were added to each segment since the last
read, applies those events to the saved State, and rewrites only the touched
rows. It rebuilds in full when the saved files are missing, or when a segment
changed before its saved offset. A union merge or a hand edit does that. A new
segment, after a rotation, is read from byte 0 with no full rebuild.
"""

import fcntl
import hashlib
import json
import os
import pickle
import sqlite3
import time
from pathlib import Path

from . import fold, store

DB_NAME = "kimemory.db"
STATE_NAME = "kimemory.db-state"
LOCK_NAME = "kimemory.db-lock"
STATE_VERSION = 2
SCHEMA_SQL = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE records (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, type TEXT NOT NULL,
  name TEXT NOT NULL, description TEXT NOT NULL, body TEXT NOT NULL,
  account TEXT NOT NULL, repo TEXT NOT NULL, status TEXT NOT NULL,
  created TEXT NOT NULL, updated TEXT NOT NULL, extra TEXT NOT NULL);
CREATE TABLE attempts (
  id TEXT PRIMARY KEY, problem TEXT NOT NULL, author TEXT NOT NULL,
  round TEXT NOT NULL, sample TEXT NOT NULL, accepted INTEGER NOT NULL,
  backfilled INTEGER NOT NULL, what TEXT NOT NULL, files TEXT NOT NULL,
  predicted TEXT NOT NULL, domain TEXT NOT NULL, account TEXT NOT NULL,
  repo TEXT NOT NULL, created TEXT NOT NULL, observation TEXT);
CREATE INDEX attempts_problem ON attempts (problem);
CREATE TABLE aliases (alias TEXT PRIMARY KEY, target TEXT NOT NULL);
CREATE TABLE anomalies (seq INTEGER PRIMARY KEY, text TEXT NOT NULL);
CREATE VIRTUAL TABLE records_fts USING fts5(
  name, description, body, attempts, tokenize='porter unicode61');
"""
RECORD_SQL = """INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
  ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, type=excluded.type,
  name=excluded.name, description=excluded.description, body=excluded.body,
  account=excluded.account, repo=excluded.repo, status=excluded.status,
  created=excluded.created, updated=excluded.updated, extra=excluded.extra"""
ATTEMPT_SQL = "INSERT OR REPLACE INTO attempts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"


class Busy(Exception):
    """Another process holds the index lock."""


def db_path(root: Path | None = None) -> Path:
    return (root or store.store_dir()) / DB_NAME


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _fact_row(f: dict) -> tuple:
    status = "retired" if f["retired"] else "active"
    extra = {"source": f["source"], "retired": f["retired"], "actor": f["actor"]}
    return (f["id"], "fact", f["type"], f["name"], f["description"], f["body"],
            f["account"], f["repo"], status, f["created"], f["updated"], _dump(extra))


def _problem_row(p: dict) -> tuple:
    extra = {k: p[k] for k in ("slug", "domain", "opened_round", "source",
                               "status_reason", "cites", "actor")}
    return (p["id"], "problem", "problem", p["name"], "", p["notes"],
            p["account"], p["repo"], p["status"], p["created"], p["updated"], _dump(extra))


def _attempt_row(state: fold.State, a: dict) -> tuple:
    observation = _dump(a["observation"]) if a["observation"] else None
    return (a["id"], state.resolve(a["problem"]), a["author"], a["round"],
            a["sample"] or "", int(bool(a["accepted"])), int(bool(a["backfilled"])),
            a["what"], _dump(a["files"]), _dump(a["predicted"]), a["domain"],
            a["account"], a["repo"], a["created"], observation)


def _write_dirty(con: sqlite3.Connection, state: fold.State) -> None:
    """Write every record the fold marked dirty, then clear the marks."""
    dirty = state.dirty
    problems = {i for k, i in dirty if k == "problem" and i in state.problems}
    texts: dict[str, list[str]] = {p: [] for p in problems}
    if problems:
        for a in state.attempts.values():
            pid = state.resolve(a["problem"])
            if pid in texts:
                texts[pid].append(a["what"])
    for kind, ident in sorted(dirty):
        if kind == "attempt":
            con.execute(ATTEMPT_SQL, _attempt_row(state, state.attempts[ident]))
            continue
        if kind == "fact":
            f = state.facts[ident]
            row, fts = _fact_row(f), (f["name"], f["description"], f["body"], "")
        else:
            p = state.problems[ident]
            row = _problem_row(p)
            fts = (p["name"], p["slug"], p["notes"], "\n".join(sorted(texts[ident])))
        con.execute(RECORD_SQL, row)
        rowid = con.execute("SELECT rowid FROM records WHERE id = ?", (ident,)).fetchone()[0]
        con.execute("DELETE FROM records_fts WHERE rowid = ?", (rowid,))
        con.execute("INSERT INTO records_fts (rowid, name, description, body, attempts) "
                    "VALUES (?,?,?,?,?)", (rowid, *fts))
    state.dirty = set()


def _write_small_tables(con, state: fold.State, broken: list, signature: str) -> None:
    con.execute("DELETE FROM aliases")
    con.executemany("INSERT INTO aliases VALUES (?,?)", sorted(state.aliases.items()))
    con.execute("DELETE FROM anomalies")
    con.executemany("INSERT INTO anomalies (text) VALUES (?)",
                    [(a,) for a in state.all_anomalies()])
    for key, value in (("signature", signature), ("broken", _dump(broken))):
        con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))


def _prefix_hash(path: Path, size: int) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        remaining = size
        while remaining:
            chunk = handle.read(min(remaining, 1 << 20))
            if not chunk:
                break
            digest.update(chunk)
            remaining -= len(chunk)
    return digest.hexdigest()


def _load_saved(root: Path) -> dict | None:
    try:
        with open(root / STATE_NAME, "rb") as handle:
            saved = pickle.load(handle)
    except (OSError, pickle.PickleError, EOFError, AttributeError, ValueError):
        return None
    if not isinstance(saved, dict) or saved.get("version") != STATE_VERSION:
        return None
    return saved if db_path(root).exists() else None


def _save(root: Path, saved: dict) -> None:
    tmp = root / f"{STATE_NAME}-tmp{os.getpid()}"
    with open(tmp, "wb") as handle:
        pickle.dump(saved, handle, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, root / STATE_NAME)


def plan(root: Path, saved: dict | None) -> tuple[str, int]:
    """Return ('fresh' | 'incremental' | 'full', bytes to read)."""
    segs = store.segments(root)
    total = sum(p.stat().st_size for p in segs)
    if saved is None:
        return "full", total
    known = saved["segments"]
    if set(known) - {p.name for p in segs}:
        return "full", total
    pending = 0
    for seg in segs:
        size = seg.stat().st_size
        offset, digest = known.get(seg.name, (0, ""))
        if size < offset or (offset and _prefix_hash(seg, offset) != digest):
            return "full", total
        pending += size - offset
    return ("fresh" if pending == 0 else "incremental"), pending


def _read_new(root: Path, saved: dict) -> tuple[list[dict], list[str]]:
    events, broken = [], []
    for seg in store.segments(root):
        offset, _ = saved["segments"].get(seg.name, (0, ""))
        data, new_offset = store.read_tail(seg, offset)
        if not data:
            continue
        first_line = saved["lines"].get(seg.name, 0) + 1
        found, bad = store.parse_lines(data, seg.name, first_line)
        events += found
        broken += bad
        saved["lines"][seg.name] = first_line - 1 + data.count(b"\n")
        saved["segments"][seg.name] = (new_offset, _prefix_hash(seg, new_offset))
    return events, broken


def _full(root: Path) -> dict:
    saved = {"version": STATE_VERSION, "state": fold.State(), "segments": {},
             "lines": {}, "broken": []}
    events, broken = _read_new(root, saved)
    state = fold.fold(events, saved["state"])
    saved["broken"] = broken
    tmp = db_path(root).with_name(f"{DB_NAME}-tmp{os.getpid()}")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA_SQL)
        with con:
            _write_dirty(con, state)
            _write_small_tables(con, state, broken, store.signature(root))
    finally:
        con.close()
    os.replace(tmp, db_path(root))
    _save(root, saved)
    return saved


def _incremental(root: Path, saved: dict) -> dict:
    events, broken = _read_new(root, saved)
    state = fold.fold(events, saved["state"])
    saved["broken"] = saved["broken"] + broken
    con = sqlite3.connect(db_path(root))
    try:
        with con:
            _write_dirty(con, state)
            _write_small_tables(con, state, saved["broken"], store.signature(root))
    finally:
        con.close()
    _save(root, saved)
    return saved


class _IndexLock:
    def __init__(self, root: Path, wait: float | None):
        self.path, self.wait, self.fd = root / LOCK_NAME, wait, None

    def __enter__(self):
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = None if self.wait is None else time.monotonic() + self.wait
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | (0 if deadline is None else fcntl.LOCK_NB))
                return self
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    os.close(self.fd)
                    raise Busy() from None
                time.sleep(0.05)

    def __exit__(self, *exc):
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        os.close(self.fd)


def update(root: Path | None = None, force_full: bool = False,
           budget_bytes: int | None = None, lock_wait: float | None = None) -> str:
    """Bring the index up to date. Return the mode used.

    With budget_bytes, the call reads at most that many bytes. When the work is
    larger, it leaves the index as it is and returns 'stale', or 'missing' when
    no index exists yet.
    """
    root = root or store.store_dir()
    root.mkdir(parents=True, exist_ok=True)
    with _IndexLock(root, lock_wait):
        saved = None if force_full else _load_saved(root)
        mode, size = ("full", 0) if force_full else plan(root, saved)
        if mode == "fresh":
            return mode
        if budget_bytes is not None and size > budget_bytes:
            return "stale" if db_path(root).exists() else "missing"
        if mode == "full":
            _full(root)
        else:
            _incremental(root, saved)
        return mode


def rebuild(root: Path | None = None) -> dict:
    """Rebuild in full. Return a report with counts, broken lines and the hash."""
    root = root or store.store_dir()
    update(root, force_full=True)
    saved = _load_saved(root)
    state = saved["state"]
    con = sqlite3.connect(db_path(root))
    try:
        digest = content_hash(con)
    finally:
        con.close()
    return {"events": len(state.seen), "broken": saved["broken"],
            "anomalies": state.all_anomalies(), "facts": len(state.facts),
            "problems": len(state.problems), "attempts": len(state.attempts),
            "hash": digest}


def content_hash(con: sqlite3.Connection) -> str:
    """Hash the canonical, sorted table content. File bytes do not count."""
    digest = hashlib.sha256()
    for table, order in (("records", "id"), ("attempts", "id"), ("aliases", "alias"),
                         ("anomalies", "text")):
        cols = "*" if table != "anomalies" else "text"
        for row in con.execute(f"SELECT {cols} FROM {table} ORDER BY {order}"):
            digest.update(_dump([table, *row]).encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()


def connect(root: Path | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(db_path(root))
    con.row_factory = sqlite3.Row
    return con


def open_index(root: Path | None = None) -> sqlite3.Connection:
    """Return a connection to an up-to-date index."""
    root = root or store.store_dir()
    update(root)
    return connect(root)

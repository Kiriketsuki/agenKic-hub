"""Gitignored SQLite index with FTS5 search, kept in step with the event log.

kioku.db holds two groups of tables. The public tables (records, attempts,
attempt_files, aliases, anomalies, records_fts, attempts_fts) serve the CLI.
The st_* tables hold the fold state and the read position of each segment.
kioku.db-lock is the lock that one index writer holds at a time.

update() reads each segment once, from a short window before its saved offset
to the end. The window must match its saved hash and the file must be the same
inode, or the update folds the whole log again. A union merge or a pull writes
a new file, so it always gets a full fold. An incremental update applies the
new events to the saved state. It runs only when every new event sorts after
the newest event already applied and no new event is a merge. Then it writes
only the touched rows, in one transaction. So the incremental result equals a
full fold for every arrival order.
"""

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from . import fold, store
from .lock import lock_fd, unlock_fd

DB_NAME = "kioku.db"
LOCK_NAME = "kioku.db-lock"
STATE_VERSION = "4"
WINDOW = 64 * 1024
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
  repo TEXT NOT NULL, created TEXT NOT NULL, observation TEXT,
  axis TEXT NOT NULL DEFAULT '', assumption TEXT NOT NULL DEFAULT '');
CREATE TABLE attempt_files (
  attempt_id TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY (attempt_id, path));
CREATE INDEX attempt_files_path ON attempt_files (path);
CREATE INDEX attempts_problem ON attempts (problem);
CREATE TABLE aliases (alias TEXT PRIMARY KEY, target TEXT NOT NULL);
CREATE TABLE anomalies (seq INTEGER PRIMARY KEY, text TEXT NOT NULL);
CREATE VIRTUAL TABLE records_fts USING fts5(
  name, description, body, tokenize='porter unicode61');
CREATE VIRTUAL TABLE attempts_fts USING fts5(
  what, assumption, missed, fixed, tokenize='porter unicode61');
CREATE TABLE st_facts (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE st_problems (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE st_attempts (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE st_seen (eid TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE st_orphans (missing TEXT NOT NULL, eid TEXT NOT NULL, data TEXT NOT NULL,
  PRIMARY KEY (missing, eid)) WITHOUT ROWID;
CREATE TABLE st_anomalies (text TEXT NOT NULL);
CREATE TABLE st_broken (text TEXT NOT NULL);
CREATE TABLE st_segments (name TEXT PRIMARY KEY, inode TEXT NOT NULL,
  offset INTEGER NOT NULL, window TEXT NOT NULL, lines INTEGER NOT NULL);
"""
RECORD_SQL = """INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
  ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, type=excluded.type,
  name=excluded.name, description=excluded.description, body=excluded.body,
  account=excluded.account, repo=excluded.repo, status=excluded.status,
  created=excluded.created, updated=excluded.updated, extra=excluded.extra"""
# An observation updates the same row that the attempt search index references.
ATTEMPT_SQL = """INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
  ON CONFLICT(id) DO UPDATE SET problem=excluded.problem, observation=excluded.observation
  RETURNING rowid"""


class Busy(Exception):
    """Another process holds the index lock."""


class NeedFull(Exception):
    """The saved state cannot take the new bytes. Fold the whole log."""


def db_path(root: Path | None = None) -> Path:
    return (root or store.store_dir()) / DB_NAME


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------- state in rows

class RowMap:
    """A dict-like view of one st_* table. It loads rows on demand."""

    def __init__(self, con: sqlite3.Connection, table: str):
        self.con, self.table, self.cache, self.changed = con, table, {}, set()

    def get(self, ident, default=None):
        if ident not in self.cache:
            row = self.con.execute(f"SELECT data FROM {self.table} WHERE id = ?",
                                   (ident,)).fetchone()
            self.cache[ident] = json.loads(row[0]) if row else None
        value = self.cache[ident]
        return default if value is None else value

    def __getitem__(self, ident):
        value = self.get(ident)
        if value is None:
            raise KeyError(ident)
        return value

    def __contains__(self, ident) -> bool:
        return self.get(ident) is not None

    def __setitem__(self, ident, value) -> None:
        self.cache[ident] = value
        self.changed.add(ident)

    def items(self):
        raise NeedFull("a scan of all records needs the full fold")

    def flush(self) -> None:
        self.con.executemany(f"INSERT OR REPLACE INTO {self.table} VALUES (?, ?)",
                             [(i, _dump(self.cache[i])) for i in sorted(self.changed)])
        self.changed = set()


class RowSet:
    def __init__(self, con: sqlite3.Connection):
        self.con, self.added = con, set()

    def __contains__(self, eid) -> bool:
        if eid in self.added:
            return True
        return self.con.execute("SELECT 1 FROM st_seen WHERE eid = ?", (eid,)).fetchone() is not None

    def add(self, eid) -> None:
        self.added.add(eid)

    def flush(self) -> None:
        self.con.executemany("INSERT OR IGNORE INTO st_seen VALUES (?)",
                             [(e,) for e in self.added])


class RowOrphans(fold.Orphans):
    def __init__(self, con: sqlite3.Connection):
        super().__init__()
        self.con, self.removed = con, set()

    def pop(self, missing):
        rows = self.con.execute("SELECT data FROM st_orphans WHERE missing = ?",
                                (missing,)).fetchall()
        if rows:
            self.removed.add(missing)
        return [json.loads(r[0]) for r in rows] + super().pop(missing)

    def keys(self):
        raise NeedFull("a scan of all waiting events needs the full fold")

    def flush(self) -> None:
        self.con.executemany("DELETE FROM st_orphans WHERE missing = ?",
                             [(m,) for m in self.removed])
        self.con.executemany("INSERT OR REPLACE INTO st_orphans VALUES (?, ?, ?)",
                             [(m, e["eid"], _dump(e)) for m, evs in self.waiting.items()
                              for e in evs])


def _load_state(con: sqlite3.Connection) -> fold.State:
    state = fold.State(facts=RowMap(con, "st_facts"), problems=RowMap(con, "st_problems"),
                       attempts=RowMap(con, "st_attempts"), orphans=RowOrphans(con),
                       seen=RowSet(con))
    state.aliases = dict(con.execute("SELECT alias, target FROM aliases"))
    return state


def _flush_state(con: sqlite3.Connection, state: fold.State) -> None:
    for part in (state.facts, state.problems, state.attempts, state.seen, state.orphans):
        part.flush()
    con.executemany("INSERT INTO st_anomalies VALUES (?)", [(a,) for a in state.anomalies])


def _dump_state(con: sqlite3.Connection, state: fold.State) -> None:
    for table, values in (("st_facts", state.facts), ("st_problems", state.problems),
                          ("st_attempts", state.attempts)):
        con.executemany(f"INSERT INTO {table} VALUES (?, ?)",
                        [(i, _dump(v)) for i, v in values.items()])
    con.executemany("INSERT INTO st_seen VALUES (?)", [(e,) for e in state.seen])
    con.executemany("INSERT INTO st_orphans VALUES (?, ?, ?)",
                    [(m, e["eid"], _dump(e)) for m, evs in state.orphans.items() for e in evs])
    con.executemany("INSERT INTO st_anomalies VALUES (?)", [(a,) for a in state.anomalies])


# ---------------------------------------------------------------- public rows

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
            a["account"], a["repo"], a["created"], observation, a["axis"], a["assumption"])


def _write_attempt(con: sqlite3.Connection, state: fold.State, a: dict) -> None:
    rowid = con.execute(ATTEMPT_SQL, _attempt_row(state, a)).fetchone()[0]
    # Observations never change the files. Repeated paths need only one row.
    con.executemany("INSERT OR IGNORE INTO attempt_files VALUES (?, ?)",
                    ((a["id"], path) for path in a["files"]))
    outcome = a["observation"] or {}
    missed = "\n".join(outcome.get("missed", []))
    fixed = "\n".join(outcome.get("fixed", []))
    con.execute("DELETE FROM attempts_fts WHERE rowid = ?", (rowid,))
    con.execute("INSERT INTO attempts_fts (rowid, what, assumption, missed, fixed) "
                "VALUES (?,?,?,?,?)", (rowid, a["what"], a["assumption"], missed, fixed))


def _write_dirty(con: sqlite3.Connection, state: fold.State) -> None:
    """Keep each search row in the same scope as the text it indexes."""
    for kind, ident in sorted(state.dirty):
        if kind == "attempt":
            _write_attempt(con, state, state.attempts[ident])
            continue
        if kind == "fact":
            f = state.facts[ident]
            row, fts = _fact_row(f), (f["name"], f["description"], f["body"])
        elif kind == "problem":
            p = state.problems[ident]
            row = _problem_row(p)
            fts = (p["name"], p["slug"], p["notes"])
        else:
            continue
        con.execute(RECORD_SQL, row)
        rowid = con.execute("SELECT rowid FROM records WHERE id = ?", (ident,)).fetchone()[0]
        con.execute("DELETE FROM records_fts WHERE rowid = ?", (rowid,))
        con.execute("INSERT INTO records_fts (rowid, name, description, body) "
                    "VALUES (?,?,?,?)", (rowid, *fts))
    state.dirty = set()


def _write_summary(con: sqlite3.Connection, aliases: dict, last_key: str, root: Path) -> None:
    con.execute("DELETE FROM aliases")
    con.executemany("INSERT INTO aliases VALUES (?,?)", sorted(aliases.items()))
    con.execute("DELETE FROM anomalies")
    con.execute("""INSERT INTO anomalies (text) SELECT text FROM (
        SELECT text FROM st_anomalies UNION ALL
        SELECT eid || ': ' || json_extract(data, '$.op') || ' names unknown record ' || missing
        FROM st_orphans) ORDER BY text""")
    broken = [r[0] for r in con.execute("SELECT text FROM st_broken")]
    for name, value in (("version", STATE_VERSION), ("last_key", last_key),
                        ("signature", store.signature(root)), ("broken", _dump(broken))):
        con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (name, value))


# ---------------------------------------------------------------- reading

def _inode(stat: os.stat_result) -> str:
    return f"{stat.st_dev}:{stat.st_ino}"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _segment_rows(con) -> dict:
    return {r[0]: r[1:] for r in con.execute(
        "SELECT name, inode, offset, window, lines FROM st_segments")}


def _pending(root: Path, saved: dict) -> int:
    """Return the bytes to read. Raise NeedFull when a segment was rewritten."""
    segs = {p.name: p for p in store.segments(root)}
    if set(saved) - set(segs):
        raise NeedFull("a segment disappeared")
    total = 0
    for name, path in segs.items():
        stat = path.stat()
        inode, offset, _, _ = saved.get(name, (_inode(stat), 0, _sha(b""), 0))
        if inode != _inode(stat) or stat.st_size < offset:
            raise NeedFull(f"{name} was rewritten")
        total += stat.st_size - offset
    return total


def _read_segment(path: Path, saved_row) -> tuple[bytes, tuple, int]:
    """Read one segment once. Return (new complete lines, new st row, first line).

    The window check and the new lines come from the same open file, so a pull
    between two reads cannot mix two versions of the file.
    """
    with open(path, "rb") as handle:
        stat = os.fstat(handle.fileno())
        inode, offset, window, lines = saved_row or (_inode(stat), 0, _sha(b""), 0)
        if inode != _inode(stat) or stat.st_size < offset:
            raise NeedFull(f"{path.name} was rewritten")
        start = max(0, offset - WINDOW)
        handle.seek(start)
        data = handle.read()
    if _sha(data[:offset - start]) != window:
        raise NeedFull(f"{path.name} changed before the saved offset")
    tail = data[offset - start:]
    tail = tail[:tail.rfind(b"\n") + 1]
    end = offset + len(tail)
    new_window = _sha(data[max(0, end - WINDOW) - start:end - start])
    row = (path.name, inode, end, new_window, lines + tail.count(b"\n"))
    return tail, row, lines + 1


def _read_all_new(root: Path, saved: dict) -> tuple[list, list, list]:
    events, broken, rows = [], [], []
    for path in store.segments(root):
        tail, row, first = _read_segment(path, saved.get(path.name))
        found, bad = store.parse_lines(tail, path.name, first)
        events += found
        broken += bad
        rows.append(row)
    return events, broken, rows


# ---------------------------------------------------------------- update modes

def _full(root: Path) -> None:
    events, broken, rows = _read_all_new(root, {})
    state = fold.fold(events)
    last_key = max((fold.key(e) for e in events), default="")
    tmp = db_path(root).with_name(f"{DB_NAME}-tmp{os.getpid()}")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA_SQL)
        with con:
            _dump_state(con, state)
            con.executemany("INSERT INTO st_broken VALUES (?)", [(b,) for b in broken])
            con.executemany("INSERT INTO st_segments VALUES (?,?,?,?,?)", rows)
            _write_dirty(con, state)
            _write_summary(con, state.aliases, last_key, root)
    finally:
        con.close()
    os.replace(tmp, db_path(root))


def _incremental(root: Path, con: sqlite3.Connection, saved: dict) -> None:
    events, broken, rows = _read_all_new(root, saved)
    state = _load_state(con)
    last_key = con.execute("SELECT value FROM meta WHERE key='last_key'").fetchone()[0]
    fresh = [e for e in events if e["eid"] not in state.seen]
    if any(fold.key(e) <= last_key or e["op"] in fold.FULL_ONLY for e in fresh):
        raise NeedFull("an event sorts before the newest applied event")
    with con:
        fold.fold(fresh, state)
        _flush_state(con, state)
        con.executemany("INSERT INTO st_broken VALUES (?)", [(b,) for b in broken])
        con.executemany("INSERT OR REPLACE INTO st_segments VALUES (?,?,?,?,?)", rows)
        _write_dirty(con, state)
        new_key = max([last_key] + [fold.key(e) for e in fresh])
        _write_summary(con, state.aliases, new_key, root)


def _open_saved(root: Path, *, timeout: float = 5.0) -> sqlite3.Connection | None:
    if not db_path(root).exists():
        return None
    con = sqlite3.connect(db_path(root), timeout=timeout)
    try:
        # Early version 4 indexes still shared one search row across scopes.
        row = con.execute("""SELECT value FROM meta WHERE key='version'
            AND EXISTS (SELECT 1 FROM sqlite_master WHERE name='attempts_fts')""").fetchone()
    except sqlite3.Error:
        con.close()
        # A busy database must never trigger a replacement during a brief.
        if timeout == 0:
            raise
        return None
    if not row or row[0] != STATE_VERSION:
        con.close()
        return None
    return con


class _IndexLock:
    def __init__(self, root: Path, wait: float | None):
        self.path, self.wait, self.fd = root / LOCK_NAME, wait, -1

    def __enter__(self):
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = None if self.wait is None else time.monotonic() + self.wait
        while True:
            try:
                lock_fd(self.fd, exclusive=True, blocking=deadline is None)
                return self
            except BlockingIOError:
                if deadline is None or time.monotonic() >= deadline:
                    os.close(self.fd)
                    raise Busy() from None
                time.sleep(0.05)
            except OSError:
                os.close(self.fd)
                raise

    def __exit__(self, *_):
        try:
            unlock_fd(self.fd)
        finally:
            os.close(self.fd)


def update(root: Path | None = None, force_full: bool = False,
           budget_bytes: int | None = None, lock_wait: float | None = None) -> str:
    """Bring the index up to date. Return 'fresh', 'incremental' or 'full'.

    With budget_bytes, the call reads at most that many bytes. When the work is
    larger, it leaves the index as it is and returns 'stale', or 'missing' when
    no index exists yet.
    """
    root = root or store.store_dir()
    root.mkdir(parents=True, exist_ok=True)
    with _IndexLock(root, lock_wait):
        timeout = 0.0 if lock_wait == 0 else 5.0
        con = None if force_full else _open_saved(root, timeout=timeout)
        try:
            mode = _update_locked(root, con, budget_bytes)
        finally:
            if con is not None:
                con.close()
        # Windows cannot replace the database while this handle is open.
        if mode == "full":
            _full(root)
        return mode


def _update_locked(root: Path, con, budget_bytes) -> str:
    total = sum(p.stat().st_size for p in store.segments(root))
    over = budget_bytes is not None and total > budget_bytes
    if con is not None:
        saved = _segment_rows(con)
        try:
            pending = _pending(root, saved)
            if pending == 0:
                return "fresh"
            if budget_bytes is not None and pending > budget_bytes:
                return "stale"
            _incremental(root, con, saved)
            return "incremental"
        except NeedFull:
            if over:
                return "stale"
    elif over:
        return "missing"
    return "full"


def rebuild(root: Path | None = None) -> dict:
    """Fold the whole log. Return counts, broken lines, anomalies and the hash."""
    root = root or store.store_dir()
    update(root, force_full=True)
    con = sqlite3.connect(db_path(root))
    try:
        count = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
        return {
            "events": count("SELECT COUNT(*) FROM st_seen"),
            "broken": [r[0] for r in con.execute("SELECT text FROM st_broken")],
            "anomalies": [r[0] for r in con.execute("SELECT text FROM anomalies ORDER BY text")],
            "facts": count("SELECT COUNT(*) FROM records WHERE kind='fact'"),
            "problems": count("SELECT COUNT(*) FROM records WHERE kind='problem'"),
            "attempts": count("SELECT COUNT(*) FROM attempts"),
            "hash": content_hash(con),
        }
    finally:
        con.close()


def content_hash(con: sqlite3.Connection) -> str:
    """Hash the canonical, sorted table content. File bytes do not count."""
    digest = hashlib.sha256()
    for table, order in (("records", "id"), ("attempts", "id"),
                         ("attempt_files", "attempt_id, path"), ("aliases", "alias"),
                         ("anomalies", "text")):
        cols = "*" if table != "anomalies" else "text"
        for row in con.execute(f"SELECT {cols} FROM {table} ORDER BY {order}"):
            digest.update(_dump([table, *row]).encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()


def connect(root: Path | None = None, *, timeout: float = 5.0) -> sqlite3.Connection:
    con = sqlite3.connect(db_path(root), timeout=timeout)
    con.row_factory = sqlite3.Row
    return con


def open_index(root: Path | None = None) -> sqlite3.Connection:
    """Return a connection to an up-to-date index."""
    root = root or store.store_dir()
    update(root)
    return connect(root)


def open_brief(root: Path) -> sqlite3.Connection:
    """Check both locks without waiting. Never initialise a missing store."""
    # Path.glob can hide a directory read error and suggest an empty log.
    with os.scandir(root):
        pass
    with (root / store.LOCK_NAME).open("a") as lock:
        lock_fd(lock.fileno(), exclusive=False, blocking=False)
        try:
            update(root, lock_wait=0)
        finally:
            unlock_fd(lock.fileno())
    return connect(root, timeout=0)

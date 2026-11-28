"""Gitignored SQLite index with FTS5 search, rebuilt from the event log.

The index is a cache. rebuild() drops it and writes it again from the folded
state, inside one transaction, under the store lock. open_index() rebuilds it
when the segment signature changed since the last build.
"""

import hashlib
import json
import os
import sqlite3
from pathlib import Path

from . import fold, store

DB_NAME = "kimemory.db"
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
CREATE TABLE aliases (alias TEXT PRIMARY KEY, target TEXT NOT NULL);
CREATE TABLE anomalies (seq INTEGER PRIMARY KEY, text TEXT NOT NULL);
CREATE VIRTUAL TABLE records_fts USING fts5(
  id UNINDEXED, name, description, body, attempts, tokenize='porter unicode61');
"""


def db_path(root: Path | None = None) -> Path:
    return (root or store.store_dir()) / DB_NAME


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _record_rows(state: fold.State):
    for f in state.facts.values():
        status = "retired" if f["retired"] else "active"
        extra = {"source": f["source"], "retired": f["retired"], "actor": f["actor"]}
        yield (f["id"], "fact", f["type"], f["name"], f["description"], f["body"],
               f["account"], f["repo"], status, f["created"], f["updated"], _dump(extra))
    for p in state.problems.values():
        extra = {k: p[k] for k in ("slug", "domain", "opened_round", "source",
                                   "status_reason", "cites", "actor")}
        yield (p["id"], "problem", "problem", p["name"], "", p["notes"],
               p["account"], p["repo"], p["status"], p["created"], p["updated"], _dump(extra))


def _attempt_rows(state: fold.State):
    for a in state.attempts.values():
        observation = _dump(a["observation"]) if a["observation"] else None
        yield (a["id"], state.resolve(a["problem"]), a["author"], a["round"],
               a["sample"] or "", int(bool(a["accepted"])), int(bool(a["backfilled"])),
               a["what"], _dump(a["files"]), _dump(a["predicted"]), a["domain"],
               a["account"], a["repo"], a["created"], observation)


def _fts_rows(state: fold.State):
    texts: dict[str, list[str]] = {}
    for a in state.attempts.values():
        texts.setdefault(state.resolve(a["problem"]), []).append(a["what"])
    for f in state.facts.values():
        yield (f["id"], f["name"], f["description"], f["body"], "")
    for p in state.problems.values():
        yield (p["id"], p["name"], p["slug"], p["notes"], "\n".join(texts.get(p["id"], [])))


def rebuild(root: Path | None = None) -> dict:
    """Rebuild the index. Return a report with counts, broken lines and hash."""
    root = root or store.store_dir()
    with store.locked(root):
        events, broken = store.read_events(root)
        signature = store.signature(root)
    state = fold.fold(events)
    tmp = db_path(root).with_name(f"{DB_NAME}-tmp{os.getpid()}")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA_SQL)
        with con:
            con.executemany("INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            _record_rows(state))
            con.executemany("INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            _attempt_rows(state))
            con.executemany("INSERT INTO aliases VALUES (?,?)", state.aliases.items())
            con.executemany("INSERT INTO anomalies (text) VALUES (?)",
                            [(a,) for a in state.anomalies])
            con.executemany("INSERT INTO records_fts VALUES (?,?,?,?,?)", _fts_rows(state))
            con.execute("INSERT INTO meta VALUES ('signature', ?)", (signature,))
            con.execute("INSERT INTO meta VALUES ('broken', ?)", (_dump(broken),))
        digest = content_hash(con)
    finally:
        con.close()
    os.replace(tmp, db_path(root))
    return {"events": len(events), "broken": broken, "anomalies": state.anomalies,
            "facts": len(state.facts), "problems": len(state.problems),
            "attempts": len(state.attempts), "hash": digest}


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


def open_index(root: Path | None = None) -> sqlite3.Connection:
    """Return a connection to an up-to-date index, rebuilt when stale."""
    root = root or store.store_dir()
    path = db_path(root)
    if not path.exists() or _stored_signature(path) != store.signature(root):
        rebuild(root)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _stored_signature(path: Path) -> str | None:
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM meta WHERE key='signature'").fetchone()
            return row[0] if row else None
        finally:
            con.close()
    except sqlite3.Error:
        return None

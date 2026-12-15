"""Build the short session index that the hook and `kioku read` print."""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from . import scope

MARKER = "[kioku index]"
MAX_CHARS = 10_000
STALE_FETCH_SECONDS = 24 * 3600


def _age(ts: str) -> str:
    then = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    seconds = max(0, (datetime.now(timezone.utc) - then).total_seconds())
    if seconds >= 86400:
        return f"{int(seconds // 86400)}d"
    if seconds >= 3600:
        return f"{int(seconds // 3600)}h"
    return f"{int(seconds // 60)}m"


def scope_clause(account: str, repo: str, all_scopes: bool) -> tuple[str, list]:
    if all_scopes:
        return "1=1", []
    return "account = ? AND repo IN (?, ?)", [account, repo, scope.GLOBAL_REPO]


def open_problems(con, account: str, repo: str, all_scopes: bool = False) -> list:
    where, args = scope_clause(account, repo, all_scopes)
    sql = f"""
      SELECT r.id, r.name, r.repo,
        (SELECT COUNT(*) FROM attempts a WHERE a.problem = r.id) AS n_attempts,
        (SELECT COUNT(*) FROM attempts a WHERE a.problem = r.id
           AND a.observation IS NULL AND a.backfilled = 0) AS n_pending
      FROM records r
      WHERE r.kind = 'problem' AND r.status = 'open' AND {where}
      ORDER BY r.updated DESC, r.id"""
    return con.execute(sql, args).fetchall()


def pending(con, account: str, repo: str, all_scopes: bool = False) -> list:
    where, args = scope_clause(account, repo, all_scopes)
    sql = f"""SELECT * FROM attempts WHERE observation IS NULL AND backfilled = 0
              AND {where} ORDER BY created, id"""
    return con.execute(sql, args).fetchall()


def git_warning(label: str, path: Path, local_changes: bool) -> str | None:
    """Compare local refs only. This never fetches and never writes."""
    if not (path / ".git").exists():
        return None
    counts = scope.git(path, "rev-list", "--left-right", "--count", "HEAD...@{upstream}")
    notes = []
    if counts:
        ahead, behind = (int(x) for x in counts.split())
        if ahead and behind:
            notes.append(f"diverged from origin ({ahead} ahead, {behind} behind)")
        elif behind:
            notes.append(f"{behind} commits behind origin")
        elif ahead:
            notes.append(f"{ahead} commits not pushed")
    if local_changes:
        dirty = scope.git(path, "status", "--porcelain", "--", "events*.jsonl")
        if dirty:
            notes.append("event log has uncommitted lines")
    fetch_head = path / ".git" / "FETCH_HEAD"
    if fetch_head.exists():
        age = time.time() - fetch_head.stat().st_mtime
        if age > STALE_FETCH_SECONDS:
            notes.append(f"origin refs are {int(age // 86400)}d old")
    return f"WARNING {label}: " + ", ".join(notes) if notes else None


def build(con, account: str, repo: str, store_root: Path, hub_root: Path | None,
          max_chars: int = MAX_CHARS, stale: bool = False, all_scopes: bool = False) -> str:
    problems = open_problems(con, account, repo, all_scopes)
    waiting = pending(con, account, repo, all_scopes)
    oldest = _age(waiting[0]["created"]) if waiting else "-"
    scope_label = "scope=all" if all_scopes else f"account={account} repo={repo}"
    head = [
        f"{MARKER} {scope_label}: {len(problems)} open problems, "
        f"{len(waiting)} pending attempts (oldest {oldest}).",
        "Before skill, hook or rule edits and Circle spokes, run "
        "`kioku predict <id-or-slug> --what ...`. A new slug opens a problem automatically. "
        "You can also use `kioku predict --new NAME --what ...`. "
        "On a failure: `kioku search <words>`. Detail: `kioku show <id>`.",
    ]
    if stale:
        head.append("WARNING kioku: index stale. New events are not shown yet. "
                    "A background update is running.")
    for label, path, local in (("kioku", store_root, True), ("agenKic-hub", hub_root, False)):
        warning = git_warning(label, path, local) if path else None
        if warning:
            head.append(warning)
    anomalies = con.execute("SELECT COUNT(*) FROM anomalies").fetchone()[0]
    broken = json.loads(con.execute("SELECT value FROM meta WHERE key='broken'").fetchone()[0])
    if anomalies or broken:
        head.append(f"WARNING kioku: {anomalies} anomalies, {len(broken)} broken lines. "
                    "Run `kioku rebuild --check`.")
    return _fit(head, [_problem_line(p) for p in problems], max_chars)


def _problem_line(p) -> str:
    name = " ".join(p["name"].split())
    name = name if len(name) <= 140 else name[:137] + "..."
    extra = f" pending={p['n_pending']}" if p["n_pending"] else ""
    return f"- {p['id']} [{p['repo']}] {name} (attempts={p['n_attempts']}{extra})"


def _fit(head: list[str], lines: list[str], max_chars: int) -> str:
    out, used = list(head), sum(len(x) + 1 for x in head)
    for i, line in enumerate(lines):
        tail = f"... {len(lines) - i} more open problems. Run `kioku read --full` to list all."
        if used + len(line) + 1 + len(tail) + 1 > max_chars:
            out.append(tail)
            break
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)


def hub_root() -> Path | None:
    env = os.environ.get("KIOKU_HUB_DIR") or os.environ.get("SIM_HUB_DIR")
    if env:
        return Path(env)
    # bin/kioku resolves to <hub>/tools/kioku/bin/kioku.
    return Path(__file__).resolve().parents[4]

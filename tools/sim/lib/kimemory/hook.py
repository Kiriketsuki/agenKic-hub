"""SessionStart hook body. It prints the KIMemory index as plain text.

Claude Code adds SessionStart stdout to the context. The Codex lifecycle
adapter wraps plain stdout as additionalContext. The Antigravity adapter wraps
it as an injectSteps system message. So one plain-text output serves all three.
"""

import json
import os
import subprocess
import sys
import time

from . import index, report, scope, store

FETCH_EVERY_SECONDS = 3600


def parse_payload(raw: str) -> dict:
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def payload_account(data: dict) -> str | None:
    """Claude Code names its config dir in transcript_path. Use it as a hint."""
    path = data.get("transcript_path") or data.get("transcriptPath") or ""
    return "aurrigo" if isinstance(path, str) and "/.claude-aurrigo/" in path else None


def payload_cwd(data: dict) -> str:
    cwd = data.get("cwd")
    if not cwd and isinstance(data.get("workspacePaths"), list) and data["workspacePaths"]:
        cwd = data["workspacePaths"][0]
    return cwd if isinstance(cwd, str) and os.path.isdir(cwd) else os.getcwd()


def background_fetch(root) -> None:
    """Refresh KIMemory origin refs in a detached process. Never the hub."""
    if os.environ.get("SIM_NO_FETCH") or not (root / ".git").exists():
        return
    fetch_head = root / ".git" / "FETCH_HEAD"
    if fetch_head.exists() and time.time() - fetch_head.stat().st_mtime < FETCH_EVERY_SECONDS:
        return
    try:
        subprocess.Popen(["timeout", "20", "git", "-C", str(root), "fetch", "--quiet", "origin"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True,
                         env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except OSError:
        pass


def main() -> int:
    data = parse_payload(sys.stdin.read())
    cwd = payload_cwd(data)
    hint = payload_account(data)
    if hint and not os.environ.get("SIM_ACCOUNT"):
        os.environ["SIM_ACCOUNT"] = hint
    root = store.store_dir()
    if not root.exists():
        print(f"{report.MARKER} store missing at {root}. Clone Kiriketsuki/KIMemory there.")
        return 0
    account, repo = scope.account(cwd), scope.repo(cwd)
    con = index.open_index(root)
    try:
        print(report.build(con, account, repo, root, report.hub_root()))
    finally:
        con.close()
    background_fetch(root)
    return 0

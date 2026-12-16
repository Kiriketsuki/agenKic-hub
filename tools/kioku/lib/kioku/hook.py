"""SessionStart hook body. It prints the kioku index as plain text.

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
# The hook reads at most this many new log bytes before it shows the old index.
BUDGET_BYTES = int(
    os.environ.get("KIOKU_HOOK_BUDGET_BYTES")
    or os.environ.get("SIM_HOOK_BUDGET_BYTES")
    or str(4 * 1024 * 1024)
)
LOCK_WAIT_SECONDS = 1.0


def parse_payload(raw: str) -> dict:
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def payload_account(data: dict) -> str | None:
    """Claude Code names its config dir in transcript_path. Use it as a hint."""
    path = data.get("transcript_path") or data.get("transcriptPath") or ""
    return scope.account_from_path(path) if isinstance(path, str) and path else None


def payload_cwd(data: dict) -> str:
    cwd = data.get("cwd")
    if not cwd and isinstance(data.get("workspacePaths"), list) and data["workspacePaths"]:
        cwd = data["workspacePaths"][0]
    return cwd if isinstance(cwd, str) and os.path.isdir(cwd) else os.getcwd()


def _detach(code: str, *args: str, **env: str) -> None:
    if os.name == "nt":
        # The helper gets a hidden console, and its git and ssh children inherit it.
        # Do not add DETACHED_PROCESS. Windows then ignores CREATE_NO_WINDOW, the
        # helper has no console, and each child opens a visible terminal window.
        options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP |
                   subprocess.CREATE_NO_WINDOW}
    else:
        options = {"start_new_session": True}
    try:
        subprocess.Popen([sys.executable, "-I", "-c", code, *args],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env={**os.environ, **env}, **options)
    except OSError:
        pass


def background_fetch(root) -> None:
    """Refresh kioku origin refs in a detached process. Never the hub."""
    if os.environ.get("KIOKU_NO_FETCH") or os.environ.get("SIM_NO_FETCH") or not (root / ".git").exists():
        return
    fetch_head = root / ".git" / "FETCH_HEAD"
    if fetch_head.exists() and time.time() - fetch_head.stat().st_mtime < FETCH_EVERY_SECONDS:
        return
    _detach("import subprocess, sys; subprocess.run(sys.argv[1:], timeout=20)",
            "git", "-C", str(root), "fetch", "--quiet", "origin", GIT_TERMINAL_PROMPT="0")


def background_update(root) -> None:
    """Finish the index update in a detached process, so the next session is fresh."""
    lib = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import sys; sys.path.insert(0, sys.argv[1]); "
            "from kioku import index; index.update()")
    _detach(code, lib, KIOKU_DIR=str(root))


def refresh(root) -> str:
    """Update the index within the hook budget. Return the index mode."""
    try:
        mode = index.update(root, budget_bytes=BUDGET_BYTES, lock_wait=LOCK_WAIT_SECONDS)
    except index.Busy:
        mode = "stale" if index.db_path(root).exists() else "missing"
    if mode in ("stale", "missing"):
        background_update(root)
    return mode


def main() -> int:
    data = parse_payload(sys.stdin.read())
    cwd = payload_cwd(data)
    hint = payload_account(data)
    if hint and not (os.environ.get("KIOKU_ACCOUNT") or os.environ.get("SIM_ACCOUNT")):
        os.environ["KIOKU_ACCOUNT"] = hint
    root = store.store_dir()
    if not root.exists():
        print(f"{report.MARKER} store missing at {root}. Initialize or clone your private kioku repo there.")
        return 0
    account, repo = scope.account(cwd), scope.repo(cwd)
    mode = refresh(root)
    if mode == "missing":
        print(f"{report.MARKER} account={account} repo={repo}: the index is building in "
              "the background. Run `kioku read` in a minute.")
        return 0
    con = index.connect(root)
    try:
        print(report.build(con, account, repo, root, report.hub_root(),
                           stale=mode == "stale"))
    finally:
        con.close()
    background_fetch(root)
    return 0

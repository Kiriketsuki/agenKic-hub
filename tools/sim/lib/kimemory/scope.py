"""Work out the account, repo and agent for the current session."""

import json
import os
import re
import subprocess
from pathlib import Path

ACCOUNTS = ("personal", "aurrigo")
GLOBAL_REPO = "*"


def _account_map() -> dict:
    """Read the private account map from the store: config/accounts.json.

    Format: {"<account>": {"paths": ["~/dir", ...], "config_dirs": ["name", ...]}}.
    The map lives in the private data repo, so the public code holds no work paths.
    """
    from .store import store_dir
    try:
        data = json.loads((store_dir() / "config" / "accounts.json").read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def account(cwd: str | None = None) -> str:
    env = os.environ.get("SIM_ACCOUNT")
    if env in ACCOUNTS:
        return env
    rules = _account_map()
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR", "")
    paths = _candidate_paths(cwd) if rules else []
    for name, rule in rules.items():
        if name not in ACCOUNTS or not isinstance(rule, dict):
            continue
        if config_dir and any(Path(config_dir).name == d for d in rule.get("config_dirs", [])):
            return name
        for prefix in rule.get("paths", []):
            root = str(Path(prefix).expanduser())
            if any(p == root or p.startswith(root + os.sep) for p in paths):
                return name
    return "personal"


def _candidate_paths(cwd: str | None) -> list[str]:
    """Return cwd and, for a linked worktree, the main checkout path."""
    here = Path(cwd or os.getcwd()).resolve()
    out = [str(here)]
    common = git(here, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:
        main = Path(common)
        main = main.parent if main.name == ".git" else main
        out.append(str(main.resolve()))
    return out


def git(path: str | Path, *args: str, timeout: float = 3.0) -> str | None:
    """Run a read-only git command. Return stdout, or None on any failure."""
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    try:
        done = subprocess.run(["git", "-C", str(path), *args], capture_output=True,
                              text=True, timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def identity(path: str | Path) -> str | None:
    """Return a repo name that is the same in every checkout of the repo.

    The origin URL basename wins, so a linked worktree, a submodule and the
    clone on another machine all give one name. Without an origin, the main
    checkout directory (from the common git dir) is the name.
    """
    url = git(path, "config", "--get", "remote.origin.url")
    if url:
        name = url.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        name = name[:-4] if name.endswith(".git") else name
        if name:
            return name
    top = git(path, "rev-parse", "--show-toplevel")
    if not top:
        return None
    common = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common and Path(common).name == ".git":
        return Path(common).parent.name
    return Path(top).name


def repo(cwd: str | None = None) -> str:
    env = os.environ.get("SIM_REPO")
    if env:
        return env
    path = Path(cwd or os.getcwd())
    top = git(path, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() == Path.home().resolve():
        return GLOBAL_REPO
    return identity(path) or Path(top).name


def agent() -> str:
    """Return the default author name, for example claude@kiwork-arch."""
    from .store import host
    name = os.environ.get("SIM_AGENT")
    if not name:
        if os.environ.get("CLAUDECODE"):
            name = "claude"
        elif any(k.startswith("CODEX_") for k in os.environ):
            name = "codex"
        elif any(k.startswith("ANTIGRAVITY") for k in os.environ):
            name = "agy"
        else:
            name = os.environ.get("USER", "agent")
    return f"{name}@{host()}"


def _norm(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", text)


def resolve_slug(slug: str, root: Path = Path("/")) -> Path | None:
    """Map a Claude project slug, such as -home-u-dev-my-repo, to a real path.

    The slug replaces every non-alphanumeric character with '-', so one slug
    can match many paths. The walk tries the longest directory name first.
    """
    tokens = slug.lstrip("-").split("-")
    return _walk(root, tokens)


def _walk(base: Path, tokens: list[str]) -> Path | None:
    if not tokens:
        return base
    try:
        names = {_norm(p.name): p for p in base.iterdir() if p.is_dir()}
    except OSError:
        return None
    for size in range(len(tokens), 0, -1):
        key = "-".join(tokens[:size])
        if key in names:
            found = _walk(names[key], tokens[size:])
            if found:
                return found
    return None


def repo_for_slug(slug: str) -> str:
    path = resolve_slug(slug)
    if path is None:
        return slug
    if path.resolve() == Path.home().resolve():
        return GLOBAL_REPO
    if path.name == ".git" or ".git" in path.parts:
        # A submodule git dir, such as <repo>/.git/modules/<name>.
        return path.name
    return identity(path) or path.name

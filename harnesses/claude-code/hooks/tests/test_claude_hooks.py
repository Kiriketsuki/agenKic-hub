"""Offline pytest suite for Claude Code hooks and settings example."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent
SETTINGS_EXAMPLE = HOOKS_DIR.parent / "settings.hooks.example.json"


def run_hook(
    script_name: str,
    payload: dict | None = None,
    *,
    args: list[str] | None = None,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one hook script with JSON stdin and isolated environment."""
    cmd = ["bash", str(HOOKS_DIR / script_name), *(args or [])]
    stdin_text = json.dumps(payload) if payload is not None else ""
    return subprocess.run(
        cmd,
        input=stdin_text,
        text=True,
        capture_output=True,
        cwd=cwd,
        env=env,
        check=False,
    )


def init_git_repo(path: Path, remote_url: str | None = None) -> Path:
    """Create a temporary git repository, optionally with an origin remote."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    if remote_url is not None:
        subprocess.run(["git", "remote", "add", "origin", remote_url], cwd=path, check=True)
    return path


def write_shim(bin_dir: Path, name: str, body: str) -> Path:
    """Create an executable bash shim inside bin_dir."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    script = bin_dir / name
    script.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def base_env(bin_dir: Path | None = None, **extra: str) -> dict[str, str]:
    """Return a clean environment copy with optional PATH shim directory."""
    env = os.environ.copy()
    for key in (
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "AGENKIC_MERGE_GATE",
        "PW_REAPER_DRY_RUN",
        "PW_REAPER_IDLE_SECS",
        "PW_REAPER_SWEEP_SECS",
        "PW_REAPER_PROC_DIR",
        "BASH_ENV",
    ):
        env.pop(key, None)
    if bin_dir is not None:
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env.update(extra)
    return env


def killed_term_pids(kill_log: Path) -> set[str]:
    """Parse PIDs passed to kill -TERM in the kill shim log."""
    if not kill_log.exists():
        return set()
    pids: set[str] = set()
    for line in kill_log.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if parts and parts[0] == "-TERM":
            pids.update(parts[1:])
    return pids


def setup_reaper_env(
    tmp_path: Path,
    procs: list[tuple[int, int, int, str, str]],
) -> tuple[dict[str, str], Path, Path, Path]:
    """Create fake /proc tree plus ps, kill, and sleep shims for playwright-reaper."""
    proc_dir = tmp_path / "proc"
    proc_dir.mkdir(parents=True, exist_ok=True)
    ps_lines: list[str] = []
    for pid, ppid, age, comm, args in procs:
        entry = proc_dir / str(pid)
        entry.mkdir(parents=True, exist_ok=True)
        (entry / "comm").write_text(f"{comm}\n", encoding="utf-8")
        (entry / "status").write_text(f"Name:\t{comm}\nPPid:\t{ppid}\n", encoding="utf-8")
        ps_lines.append(f"{pid} {ppid} {age} {args}")

    ps_out = tmp_path / "ps_out.txt"
    ps_out.write_text("\n".join(ps_lines) + ("\n" if ps_lines else ""), encoding="utf-8")
    ps_log = tmp_path / "ps_args.log"
    kill_log = tmp_path / "kill.log"

    bin_dir = tmp_path / "bin"
    write_shim(
        bin_dir,
        "ps",
        f'printf "%s\\n" "$*" >> "{ps_log}"\ncat "{ps_out}"',
    )
    write_shim(
        bin_dir,
        "kill",
        f'printf "%s\\n" "$*" >> "{kill_log}"\nexit 0',
    )
    write_shim(bin_dir, "sleep", "exit 0")

    bash_env = tmp_path / "bash_env.sh"
    bash_env.write_text("enable -n kill\n", encoding="utf-8")

    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    env = base_env(
        bin_dir,
        PW_REAPER_PROC_DIR=str(proc_dir),
        PW_REAPER_IDLE_SECS="600",
        PW_REAPER_DRY_RUN="0",
        XDG_RUNTIME_DIR=str(runtime_dir),
        BASH_ENV=str(bash_env),
    )
    return env, ps_log, kill_log, runtime_dir


def make_gh_auth_shim(
    bin_dir: Path,
    log_path: Path,
    status_text: str,
    tokens: dict[str, str],
    *,
    status_exit: int = 0,
) -> None:
    """Create an offline gh shim for auth status and auth token."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    status_file = bin_dir / "gh_status.txt"
    status_file.write_text(status_text, encoding="utf-8")
    cases = "\n".join(
        f'      "{user}") printf "%s\\n" "{tok}"; exit 0 ;;'
        for user, tok in tokens.items()
    )
    write_shim(
        bin_dir,
        "gh",
        f'printf "%s\\n" "$*" >> "{log_path}"\n'
        'if [ "$1" = "auth" ] && [ "$2" = "status" ]; then\n'
        f'  cat "{status_file}"\n'
        f"  exit {status_exit}\n"
        "fi\n"
        'if [ "$1" = "auth" ] && [ "$2" = "token" ] && [ "$3" = "--user" ]; then\n'
        '  case "$4" in\n'
        f"{cases}\n"
        "    *) exit 1 ;;\n"
        "  esac\n"
        "fi\n"
        "exit 1",
    )


# --- H-2 & H-4: settings.hooks.example.json ---


def test_settings_example_scopes_hooks_and_agent_matcher() -> None:
    data = json.loads(SETTINGS_EXAMPLE.read_text(encoding="utf-8"))
    pre_tool_use = data["hooks"]["PreToolUse"]

    bash_entry = next(entry for entry in pre_tool_use if entry["matcher"] == "Bash")
    gh_checks = [
        hook
        for hook in bash_entry["hooks"]
        if "gh-check-before-create.sh" in hook["command"]
    ]
    assert len(gh_checks) == 2
    by_if = {hook.get("if"): hook["command"] for hook in gh_checks}
    assert by_if.get("Bash(git *)") == 'bash "$HOME/.claude/hooks/gh-check-before-create.sh" git'
    assert by_if.get("Bash(gh *)") == 'bash "$HOME/.claude/hooks/gh-check-before-create.sh" gh'

    agent_entries = [entry for entry in pre_tool_use if "TeamCreate" in entry["matcher"] or entry["matcher"] == "Agent"]
    assert len(agent_entries) == 1
    assert agent_entries[0]["matcher"] == "Agent"


# --- H-1: playwright-reaper.sh ---


def test_reaper_scopes_ps_to_current_user(tmp_path: Path) -> None:
    env, ps_log, kill_log, _ = setup_reaper_env(tmp_path, [])
    res = run_hook("playwright-reaper.sh", args=["run"], cwd=tmp_path, env=env)
    assert res.returncode == 0
    logged = ps_log.read_text(encoding="utf-8").strip()
    assert logged == f"-u {os.getuid()} -o pid=,ppid=,etimes=,args="
    assert "-eo" not in logged
    assert not kill_log.exists()


def test_reaper_kills_reparented_orphans_and_skips_live_non_claude_servers(
    tmp_path: Path,
) -> None:
    procs = [
        (1, 0, 99999, "init", "/sbin/init"),
        (200, 1, 99999, "systemd", "/lib/systemd/systemd --user"),
        # Reparented to PID 1: must be reaped with child browser.
        (101, 1, 50, "node", "node /opt/playwright-mcp"),
        (102, 101, 50, "chrome-headless", "chrome-headless-shell --headless"),
        # Reparented to systemd --user: must be reaped with child browser.
        (201, 200, 50, "npx", "npx @playwright/mcp"),
        (202, 201, 50, "chromium", "chromium --headless"),
        # Non-MCP desktop browser under systemd: must NOT be touched.
        (250, 200, 9000, "chrome", "/usr/bin/google-chrome"),
        # Live Codex server: must be skipped cleanly even if old.
        (300, 200, 5000, "codex", "codex"),
        (301, 300, 5000, "node", "node /opt/playwright-mcp"),
        (302, 301, 5000, "chrome-headless", "chrome-headless-shell --headless"),
        # Live terminal-launched server: must be skipped cleanly.
        (310, 200, 5000, "bash", "bash"),
        (311, 310, 5000, "node", "node mcp-server-playwright"),
        (312, 311, 5000, "chrome-headless", "chrome-headless-shell --headless"),
    ]
    env, _, kill_log, _ = setup_reaper_env(tmp_path, procs)
    res = run_hook("playwright-reaper.sh", args=["run"], cwd=tmp_path, env=env)
    assert res.returncode == 0
    assert killed_term_pids(kill_log) == {"101", "102", "201", "202"}


def test_reaper_closes_only_idle_claude_browsers(tmp_path: Path) -> None:
    procs = [
        (200, 1, 99999, "systemd", "/lib/systemd/systemd --user"),
        (400, 200, 2000, "claude", "claude"),
        (401, 400, 2000, "node", "node @playwright/mcp"),
        (402, 401, 900, "chrome-headless", "chrome-headless-shell --headless"),
        (500, 200, 2000, "claude", "claude"),
        (501, 500, 2000, "node", "node @playwright/mcp"),
        (502, 501, 900, "chrome-headless", "chrome-headless-shell --headless"),
        # No stamp yet: 602 exceeds idle age, 702 does not.
        (600, 200, 2000, "claude", "claude"),
        (601, 600, 2000, "node", "node @playwright/mcp"),
        (602, 601, 700, "chrome-headless", "chrome-headless-shell --headless"),
        (700, 200, 2000, "claude", "claude"),
        (701, 700, 2000, "node", "node @playwright/mcp"),
        (702, 701, 100, "chrome-headless", "chrome-headless-shell --headless"),
    ]
    env, _, kill_log, runtime_dir = setup_reaper_env(tmp_path, procs)
    state_dir = runtime_dir / "pw-reaper"
    state_dir.mkdir(parents=True, exist_ok=True)
    # Session 400 has a fresh mark; session 500 has a stale mark; 999999 is dead.
    (state_dir / "400").write_text("", encoding="utf-8")
    stale_mark = state_dir / "500"
    stale_mark.write_text("", encoding="utf-8")
    old_ts = time.time() - 700
    os.utime(stale_mark, (old_ts, old_ts))
    dead_mark = state_dir / "999999"
    dead_mark.write_text("", encoding="utf-8")

    res = run_hook("playwright-reaper.sh", args=["run"], cwd=tmp_path, env=env)
    assert res.returncode == 0
    assert killed_term_pids(kill_log) == {"502", "602"}
    assert not dead_mark.exists()


# --- H-2 & H-3: gh-check-before-create.sh, lint-precommit.sh, large-file-check.sh ---


def test_gh_check_modes_and_cross_dir_cwd(tmp_path: Path) -> None:
    repo_handler = init_git_repo(tmp_path / "repo-handler")
    wf_dir = repo_handler / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "issue-branch-handler.yml").write_text("name: handler\n", encoding="utf-8")

    repo_plain = init_git_repo(tmp_path / "repo-plain")
    env = base_env()

    # Cross-directory: process cwd is plain repo, JSON .cwd is handler repo.
    res_block_git = run_hook(
        "gh-check-before-create.sh",
        {"tool_input": {"command": "git checkout -b bad-branch"}, "cwd": str(repo_handler)},
        args=["git"],
        cwd=repo_plain,
        env=env,
    )
    assert res_block_git.returncode == 2
    assert "does not match naming convention" in res_block_git.stderr

    # Reverse cross-directory: process cwd is handler repo, JSON .cwd is plain repo.
    res_pass_plain = run_hook(
        "gh-check-before-create.sh",
        {"tool_input": {"command": "git checkout -b bad-branch"}, "cwd": str(repo_plain)},
        args=["git"],
        cwd=repo_handler,
        env=env,
    )
    assert res_pass_plain.returncode == 0

    # Mode isolation: "git" skips gh checks, "gh" skips git checks, unknown exits 0.
    res_git_skips_gh = run_hook(
        "gh-check-before-create.sh",
        {
            "tool_input": {"command": 'git commit -m "feat: ok" && gh pr create --title "bad"'},
            "cwd": str(repo_handler),
        },
        args=["git"],
        cwd=tmp_path,
        env=env,
    )
    assert res_git_skips_gh.returncode == 0

    res_gh_skips_git = run_hook(
        "gh-check-before-create.sh",
        {
            "tool_input": {"command": 'git checkout -b bad && gh pr create --title "feat: ok"'},
            "cwd": str(repo_handler),
        },
        args=["gh"],
        cwd=tmp_path,
        env=env,
    )
    assert res_gh_skips_git.returncode == 0

    res_gh_blocks_pr = run_hook(
        "gh-check-before-create.sh",
        {"tool_input": {"command": 'gh pr create --title "bad"'}, "cwd": str(repo_handler)},
        args=["gh"],
        cwd=tmp_path,
        env=env,
    )
    assert res_gh_blocks_pr.returncode == 2

    res_all_blocks_git = run_hook(
        "gh-check-before-create.sh",
        {"tool_input": {"command": "git checkout -b bad-branch"}, "cwd": str(repo_handler)},
        cwd=tmp_path,
        env=env,
    )
    assert res_all_blocks_git.returncode == 2

    res_unknown_mode = run_hook(
        "gh-check-before-create.sh",
        {"tool_input": {"command": "git checkout -b bad-branch"}, "cwd": str(repo_handler)},
        args=["invalid"],
        cwd=tmp_path,
        env=env,
    )
    assert res_unknown_mode.returncode == 0


def test_gh_check_pr_merge_runs_gh_in_cwd_subshell(tmp_path: Path) -> None:
    repo = init_git_repo(tmp_path / "target-repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    bin_dir = tmp_path / "bin"
    gh_log = tmp_path / "gh_merge.log"
    write_shim(
        bin_dir,
        "gh",
        f'printf "%s|%s\\n" "$(pwd -P)" "$*" >> "{gh_log}"\n'
        'if [ "$1" = "pr" ] && [ "$2" = "view" ]; then\n'
        '  echo "true"\n'
        "  exit 0\n"
        "fi\n"
        "exit 0",
    )
    env = base_env(bin_dir)

    res = run_hook(
        "gh-check-before-create.sh",
        {"tool_input": {"command": "gh pr merge 42 --squash"}, "cwd": str(repo)},
        args=["gh"],
        cwd=outside,
        env=env,
    )
    assert res.returncode == 2
    assert "DRAFT" in res.stderr
    logged = gh_log.read_text(encoding="utf-8").strip()
    assert logged.startswith(f"{repo.resolve()}|pr view 42")


def test_lint_precommit_runs_relative_to_cwd_repo_root(tmp_path: Path) -> None:
    repo = init_git_repo(tmp_path / "py-repo")
    (repo / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()

    bin_dir = tmp_path / "bin"
    ruff_log = tmp_path / "ruff.log"
    write_shim(
        bin_dir,
        "ruff",
        f'printf "%s|%s\\n" "$(pwd -P)" "$*" >> "{ruff_log}"\n'
        'echo "E001 lint failure" >&2\n'
        "exit 1",
    )
    env = base_env(bin_dir)

    res = run_hook(
        "lint-precommit.sh",
        {"tool_input": {"command": 'git commit -m "feat: add demo"'}, "cwd": str(repo)},
        cwd=outside,
        env=env,
    )
    assert res.returncode == 2
    assert "E001 lint failure" in res.stderr
    assert ruff_log.read_text(encoding="utf-8").strip() == f"{repo.resolve()}|check ."


def test_large_file_check_uses_cwd_repo_root(tmp_path: Path) -> None:
    repo_large = init_git_repo(tmp_path / "repo-large")
    big_file = repo_large / "weights.bin"
    with big_file.open("wb") as handle:
        handle.truncate(105 * 1024 * 1024)

    repo_clean = init_git_repo(tmp_path / "repo-clean")
    (repo_clean / "small.txt").write_text("ok\n", encoding="utf-8")

    env = base_env()

    # Cross-dir block: process cwd is clean repo, JSON .cwd is repo_large.
    res_block = run_hook(
        "large-file-check.sh",
        {"tool_input": {"command": 'git commit -m "feat: add weights"'}, "cwd": str(repo_large)},
        cwd=repo_clean,
        env=env,
    )
    assert res_block.returncode == 2
    assert "weights.bin" in res_block.stderr

    # Cross-dir pass: process cwd is repo_large, JSON .cwd is clean repo.
    res_pass = run_hook(
        "large-file-check.sh",
        {"tool_input": {"command": 'git commit -m "feat: add small"'}, "cwd": str(repo_clean)},
        cwd=repo_large,
        env=env,
    )
    assert res_pass.returncode == 0


# --- H-4: agent-route-suggest.sh ---


def test_agent_route_suggest_session_cooldown_and_sanitization(tmp_path: Path) -> None:
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    env = base_env(XDG_RUNTIME_DIR=str(runtime_dir))

    # Session A gets nudged once, then suppressed by its own cooldown.
    res_a1 = run_hook(
        "agent-route-suggest.sh",
        {"session_id": "sess-alpha", "tool_input": {}},
        cwd=tmp_path,
        env=env,
    )
    assert res_a1.returncode == 0
    assert "[Agent Route]" in json.loads(res_a1.stdout)["hookSpecificOutput"]["additionalContext"]

    res_a2 = run_hook(
        "agent-route-suggest.sh",
        {"session_id": "sess-alpha", "tool_input": {}},
        cwd=tmp_path,
        env=env,
    )
    assert res_a2.returncode == 0
    assert res_a2.stdout == ""

    # Session B is unaffected by Session A's cooldown.
    res_b1 = run_hook(
        "agent-route-suggest.sh",
        {"session_id": "sess-beta", "tool_input": {}},
        cwd=tmp_path,
        env=env,
    )
    assert res_b1.returncode == 0
    assert "[Agent Route]" in json.loads(res_b1.stdout)["hookSpecificOutput"]["additionalContext"]

    # Unsafe characters in session_id are stripped cleanly.
    res_sanitized = run_hook(
        "agent-route-suggest.sh",
        {"session_id": "../../evil/sess?1*2", "tool_input": {}},
        cwd=tmp_path,
        env=env,
    )
    assert res_sanitized.returncode == 0
    assert (runtime_dir / "agent-route-suggest-....evilsess12").exists()

    # Empty or missing session_id falls back to UID.
    res_uid = run_hook(
        "agent-route-suggest.sh",
        {"session_id": "///", "tool_input": {}},
        cwd=tmp_path,
        env=env,
    )
    assert res_uid.returncode == 0
    assert (runtime_dir / f"agent-route-suggest-{os.getuid()}").exists()

    # Explicit subagent_type stays silent and writes no cooldown file.
    res_explicit = run_hook(
        "agent-route-suggest.sh",
        {"session_id": "sess-explicit", "tool_input": {"subagent_type": "Explore"}},
        cwd=tmp_path,
        env=env,
    )
    assert res_explicit.returncode == 0
    assert res_explicit.stdout == ""
    assert not (runtime_dir / "agent-route-suggest-sess-explicit").exists()


# --- H-5: pre-push-auth.sh ---


def test_pre_push_auth_gh_token_match_and_mismatch(tmp_path: Path) -> None:
    repo = init_git_repo(tmp_path / "work-repo", "https://github.com/my-work-org/app.git")
    bin_dir = tmp_path / "bin"
    gh_log = tmp_path / "gh.log"
    make_gh_auth_shim(
        bin_dir,
        gh_log,
        "",
        {"my-work-account": "tok-work", "my-personal-account": "tok-personal"},
    )

    # Matching GH_TOKEN succeeds without calling gh api or gh auth switch.
    env_ok = base_env(bin_dir, GH_TOKEN="tok-work")
    res_ok = run_hook(
        "pre-push-auth.sh",
        {"tool_input": {"command": "git push origin main"}, "cwd": str(repo)},
        cwd=tmp_path,
        env=env_ok,
    )
    assert res_ok.returncode == 0
    log_text = gh_log.read_text(encoding="utf-8")
    assert "api" not in log_text
    assert "switch" not in log_text

    # Mismatched GH_TOKEN fails closed with offline token instruction.
    env_bad = base_env(bin_dir, GH_TOKEN="tok-personal")
    res_bad = run_hook(
        "pre-push-auth.sh",
        {"tool_input": {"command": "git push origin main"}, "cwd": str(repo)},
        cwd=tmp_path,
        env=env_bad,
    )
    assert res_bad.returncode == 2
    assert 'GH_TOKEN="$(gh auth token --user "my-work-account")" git push' in res_bad.stderr
    log_text = gh_log.read_text(encoding="utf-8")
    assert "api" not in log_text
    assert "switch" not in log_text


def test_pre_push_auth_status_offline_and_inline_token(tmp_path: Path) -> None:
    repo = init_git_repo(tmp_path / "work-repo", "https://github.com/my-work-org/app.git")
    bin_dir = tmp_path / "bin"
    gh_log = tmp_path / "gh.log"
    status_work_active = (
        "github.com\n"
        "  X Failed to log in to github.com account my-personal-account (keyring)\n"
        "  - Active account: false\n"
        "  X Failed to log in to github.com account my-work-account (keyring)\n"
        "  - Active account: true\n"
    )
    make_gh_auth_shim(
        bin_dir,
        gh_log,
        status_work_active,
        {"my-work-account": "tok-work", "my-personal-account": "tok-personal"},
        status_exit=1,
    )
    env = base_env(bin_dir)

    res_ok = run_hook(
        "pre-push-auth.sh",
        {"tool_input": {"command": "git push origin main"}, "cwd": str(repo)},
        cwd=tmp_path,
        env=env,
    )
    assert res_ok.returncode == 0

    # Switch status to personal active; plain push fails closed, inline work token succeeds.
    status_personal_active = (
        "github.com\n"
        "  ✓ Logged in to github.com account my-work-account (keyring)\n"
        "  - Active account: false\n"
        "  ✓ Logged in to github.com account my-personal-account (keyring)\n"
        "  - Active account: true\n"
    )
    make_gh_auth_shim(
        bin_dir,
        gh_log,
        status_personal_active,
        {"my-work-account": "tok-work", "my-personal-account": "tok-personal"},
    )

    res_bad = run_hook(
        "pre-push-auth.sh",
        {"tool_input": {"command": "git push origin main"}, "cwd": str(repo)},
        cwd=tmp_path,
        env=env,
    )
    assert res_bad.returncode == 2
    assert 'GH_TOKEN="$(gh auth token --user "my-work-account")" git push' in res_bad.stderr

    res_inline_ok = run_hook(
        "pre-push-auth.sh",
        {
            "tool_input": {
                "command": 'GH_TOKEN="$(gh auth token --user "my-work-account")" git push origin main'
            },
            "cwd": str(repo),
        },
        cwd=tmp_path,
        env=env,
    )
    assert res_inline_ok.returncode == 0

    res_inline_bad = run_hook(
        "pre-push-auth.sh",
        {
            "tool_input": {
                "command": 'GH_TOKEN="$(gh auth token --user "my-personal-account")" git push origin main'
            },
            "cwd": str(repo),
        },
        cwd=tmp_path,
        env=env,
    )
    assert res_inline_bad.returncode == 2

    # Enterprise-only active account must not satisfy github.com target.
    status_enterprise_only = (
        "enterprise.example.com\n"
        "  ✓ Logged in to enterprise.example.com account my-work-account (keyring)\n"
        "  - Active account: true\n"
    )
    make_gh_auth_shim(
        bin_dir,
        gh_log,
        status_enterprise_only,
        {"my-work-account": "tok-work"},
    )
    res_enterprise = run_hook(
        "pre-push-auth.sh",
        {"tool_input": {"command": "git push origin main"}, "cwd": str(repo)},
        cwd=tmp_path,
        env=env,
    )
    assert res_enterprise.returncode == 2

    log_text = gh_log.read_text(encoding="utf-8")
    assert "api" not in log_text
    assert "switch" not in log_text


def test_pre_push_auth_inline_token_wins_over_session_token(tmp_path: Path) -> None:
    repo = init_git_repo(tmp_path / "work-repo", "https://github.com/my-work-org/app.git")
    bin_dir = tmp_path / "bin"
    make_gh_auth_shim(
        bin_dir,
        tmp_path / "gh.log",
        "github.com\n"
        "  ✓ Logged in to github.com account my-personal-account (keyring)\n"
        "  - Active account: true\n",
        {"my-work-account": "tok-work", "my-personal-account": "tok-personal"},
    )
    work = 'GH_TOKEN="$(gh auth token --user "my-work-account")" git push'
    personal = 'GH_TOKEN="$(gh auth token --user "my-personal-account")" git push'

    # Each case: session token, command, expected exit code.
    cases = [
        # The inline token decides, so a wrong session token does not matter.
        ("tok-personal", f"{work} origin main", 0),
        ("tok-personal", f"cd app && {work} -u origin main 2>&1 | tail -3", 0),
        ("tok-personal", f"{work} origin a && {work} origin b", 0),
        # A wrong inline token fails, also when the session token is correct.
        ("tok-work", f"{personal} origin main", 2),
        ("tok-work", f"{work} origin a && {personal} origin b", 2),
        # A push without an inline token still gets the session check.
        ("tok-personal", f"{work} origin a && git push origin b", 2),
        ("tok-personal", f"git push origin a && {work} origin b", 2),
        ("tok-work", f"{work} origin a && git push origin b", 0),
        ("tok-personal", f"{work} origin a && git -C ../other push origin b", 2),
        ("tok-personal", f'{work} origin a && git -C "../my repo" push origin b', 2),
        ("tok-personal", f"{work} origin a && git  push origin b", 2),
        ("tok-personal", f"{work} origin a && git stash push", 0),
    ]
    for session_token, command, expected in cases:
        res = run_hook(
            "pre-push-auth.sh",
            {"tool_input": {"command": command}, "cwd": str(repo)},
            cwd=tmp_path,
            env=base_env(bin_dir, GH_TOKEN=session_token),
        )
        assert res.returncode == expected, (session_token, command, res.stderr)


def test_pre_push_auth_follows_cd_before_the_push(tmp_path: Path) -> None:
    work_repo = init_git_repo(tmp_path / "work-repo", "https://github.com/my-work-org/app.git")
    personal_repo = init_git_repo(
        tmp_path / "personal-repo", "https://github.com/my-personal-name/site.git"
    )
    (work_repo / "sub dir").mkdir()
    (tmp_path / "plain").mkdir()
    bin_dir = tmp_path / "bin"
    make_gh_auth_shim(
        bin_dir,
        tmp_path / "gh.log",
        "github.com\n"
        "  ✓ Logged in to github.com account my-personal-account (keyring)\n"
        "  - Active account: true\n",
        {"my-work-account": "tok-work", "my-personal-account": "tok-personal"},
    )
    work = 'GH_TOKEN="$(gh auth token --user "my-work-account")" git push origin main'
    personal = 'GH_TOKEN="$(gh auth token --user "my-personal-account")" git push origin main'

    # Each case: cwd of the session, command, expected exit code. The session token is personal.
    cases = [
        (personal_repo, f"cd ../work-repo && {work}", 0),
        (personal_repo, f"cd ../work-repo && {personal}", 2),
        (personal_repo, "cd ../work-repo && git push origin main", 2),
        (personal_repo, f'cd "{work_repo}/sub dir" && {work}', 0),
        (personal_repo, f"cd '../work-repo' && git add . && {work}", 0),
        (work_repo, "cd ../personal-repo && git push origin main", 0),
        (work_repo, f"cd ../personal-repo && {work}", 2),
        # The folder is not certain, so the hook checks the cwd. Each push here runs in the work repo.
        (work_repo, "(cd ../personal-repo && git pull) && git push origin main", 2),
        (work_repo, "cd ../personal-repo && git pull && cd - && git push origin main", 2),
        (work_repo, 'cd ../personal-repo && git pull && cd "$WORK" && git push origin main', 2),
        (work_repo, "cd ../personal-repo && git push && cd ../work-repo && git push", 2),
        (work_repo, "cat > a.sh <<'E'\ncd ../personal-repo\nE\ngit push origin main", 2),
        (work_repo, "cd ../personal-repo && git push && git -C ../work-repo push", 2),
        (work_repo, 'cd "~/personal-repo"; git push origin main', 2),
        (work_repo, 'cd "$UNKNOWN" && git push origin main', 2),
        (work_repo, "cd ../plain && git push origin main", 2),
    ]
    for cwd, command, expected in cases:
        res = run_hook(
            "pre-push-auth.sh",
            {"tool_input": {"command": command}, "cwd": str(cwd)},
            cwd=tmp_path,
            env=base_env(bin_dir, GH_TOKEN="tok-personal"),
        )
        assert res.returncode == expected, (str(cwd), command, res.stderr)


def test_pre_push_auth_unknown_remote_and_missing_jq(tmp_path: Path) -> None:
    unknown_repo = init_git_repo(tmp_path / "unknown-repo", "https://github.com/other-org/app.git")
    res_unknown = run_hook(
        "pre-push-auth.sh",
        {"tool_input": {"command": "git push origin main"}, "cwd": str(unknown_repo)},
        cwd=tmp_path,
        env=base_env(),
    )
    assert res_unknown.returncode == 0

    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    bash_path = shutil.which("bash") or "/bin/bash"
    res_no_jq = subprocess.run(
        [bash_path, str(HOOKS_DIR / "pre-push-auth.sh")],
        input='{"tool_input":{"command":"git push origin main"}}',
        text=True,
        capture_output=True,
        cwd=tmp_path,
        env={"PATH": str(empty_bin)},
        check=False,
    )
    assert res_no_jq.returncode == 2
    assert "jq is missing" in res_no_jq.stderr


# --- stop-verify-gate.sh ---


def test_stop_verify_gate_hardening_and_retry_cap(tmp_path: Path) -> None:
    repo = init_git_repo(tmp_path / "repo")
    claude_dir = repo / ".claude"
    claude_dir.mkdir(parents=True)
    verify = claude_dir / "verify.sh"
    env = base_env()

    # 1. Stdin is isolated (< /dev/null) so cat inside verify.sh cannot block, and empty fail gets fallback text.
    verify.write_text("#!/usr/bin/env bash\ncat >/dev/null\nexit 1\n", encoding="utf-8")
    verify.chmod(0o755)
    res_empty = run_hook(
        "stop-verify-gate.sh",
        {"cwd": str(repo), "stop_hook_active": False, "session_id": "sess-empty"},
        cwd=repo,
        env=env,
    )
    assert res_empty.returncode == 0
    out_empty = json.loads(res_empty.stdout)
    assert out_empty["decision"] == "block"
    assert "verify.sh failed with no output." in out_empty["reason"]

    # 2. Default MAX_TRIES=1 allows stop when stop_hook_active is true.
    res_active = run_hook(
        "stop-verify-gate.sh",
        {"cwd": str(repo), "stop_hook_active": True, "session_id": "sess-empty"},
        cwd=repo,
        env=env,
    )
    assert res_active.returncode == 0
    out_active = json.loads(res_active.stdout)
    assert "systemMessage" in out_active
    assert "decision" not in out_active

    # 3. Single huge line is truncated to <= 8000 bytes of tail.
    verify.write_text(
        "#!/usr/bin/env bash\npython3 -c 'print(\"A\" * 12000)'\nexit 1\n",
        encoding="utf-8",
    )
    res_long = run_hook(
        "stop-verify-gate.sh",
        {"cwd": str(repo), "stop_hook_active": False, "session_id": "sess-long"},
        cwd=repo,
        env=env,
    )
    assert res_long.returncode == 0
    out_long = json.loads(res_long.stdout)
    assert out_long["decision"] == "block"
    assert len(out_long["reason"].encode("utf-8")) < 8200

    # 4. STOP_VERIFY_MAX_TRIES=2 blocks twice then allows stop on try 3, and clears state on pass.
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    verify.write_text("#!/usr/bin/env bash\necho fail >&2\nexit 1\n", encoding="utf-8")
    env_cap = base_env(XDG_RUNTIME_DIR=str(runtime_dir), STOP_VERIFY_MAX_TRIES="2")

    r1 = json.loads(
        run_hook(
            "stop-verify-gate.sh",
            {"cwd": str(repo), "stop_hook_active": False, "session_id": "sess-cap"},
            cwd=repo,
            env=env_cap,
        ).stdout
    )
    r2 = json.loads(
        run_hook(
            "stop-verify-gate.sh",
            {"cwd": str(repo), "stop_hook_active": True, "session_id": "sess-cap"},
            cwd=repo,
            env=env_cap,
        ).stdout
    )
    r3 = json.loads(
        run_hook(
            "stop-verify-gate.sh",
            {"cwd": str(repo), "stop_hook_active": True, "session_id": "sess-cap"},
            cwd=repo,
            env=env_cap,
        ).stdout
    )
    assert r1["decision"] == "block"
    assert r2["decision"] == "block"
    assert "systemMessage" in r3 and "decision" not in r3
    assert (runtime_dir / "stop-verify-gate-sess-cap").exists()

    verify.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    res_pass = run_hook(
        "stop-verify-gate.sh",
        {"cwd": str(repo), "stop_hook_active": True, "session_id": "sess-cap"},
        cwd=repo,
        env=env_cap,
    )
    assert res_pass.returncode == 0
    assert res_pass.stdout == ""
    assert not (runtime_dir / "stop-verify-gate-sess-cap").exists()

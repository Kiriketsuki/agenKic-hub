"""Hook output: marker, scope filter and the 10,000 character cap."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import attempt, ev, problem
from kioku import index, migrate, report, scope, store

HOOK = Path(__file__).resolve().parents[1] / "bin" / "kioku-hook"


def test_cap_with_700_problems(root):
    store.append([problem(f"problem number {i} " + "x" * 60) for i in range(700)], root)
    con = index.open_index(root)
    text = report.build(con, "personal", "demo", root, None)
    assert text.startswith(report.MARKER)
    assert len(text) <= report.MAX_CHARS
    assert "more open problems. Run `kioku read --full` to list all." in text.splitlines()[-1]


def test_scope_filter(root):
    other = problem("other repo problem")
    other["repo"] = "elsewhere"
    work = problem("work account problem")
    work["account"] = "work"
    store.append([problem("mine"), other, work], root)
    con = index.open_index(root)
    text = report.build(con, "personal", "demo", root, None)
    assert "mine" in text and "other repo" not in text and "work account" not in text


@pytest.mark.parametrize("command", [
    [sys.executable, str(HOOK.with_suffix(".py"))],
    pytest.param(["bash", str(HOOK)], marks=pytest.mark.skipif(
        os.name == "nt", reason="POSIX shell entry point")),
])
def test_hook_script_fails_open_and_prints_marker(root, tmp_path, command):
    store.append([problem("hook visible problem")], root)
    env = {**os.environ, "KIOKU_REPO": "demo"}
    payload = json.dumps({"cwd": str(tmp_path), "hook_event_name": "SessionStart"})
    done = subprocess.run(command, input=payload, text=True,
                          capture_output=True, env=env, timeout=30)
    assert done.returncode == 0
    assert report.MARKER in done.stdout and "hook visible problem" in done.stdout
    broken_env = {**env, "KIOKU_DIR": str(tmp_path / "missing")}
    done = subprocess.run(command, input="not json", text=True,
                          capture_output=True, env=broken_env, timeout=30)
    assert done.returncode == 0


FIXTURES = Path(__file__).resolve().parent / "fixtures"
AGY_ADAPTER = Path(__file__).resolve().parents[3] / "harnesses/antigravity/hooks/agy-hook-adapter.py"
# The adapter ships in harnesses/antigravity. Skip its tests in a tree without it.
needs_agy = pytest.mark.skipif(not AGY_ADAPTER.is_file(), reason="agy adapter not in this tree")


def test_golden_payloads_parse(root):
    from kioku import hook
    (root / "config").mkdir()
    (root / "config" / "accounts.json").write_text(
        json.dumps({"work": {"config_dirs": [".claude-work"]}})
    )
    expected = {"claude-personal": None, "claude-work": "work", "agy": None, "codex": None}
    for name, account in expected.items():
        data = hook.parse_payload((FIXTURES / f"{name}-session-start.json").read_text())
        assert hook.payload_account(data) == account
        assert hook.payload_cwd(data) == os.getcwd()  # fixture cwd does not exist here
    assert hook.parse_payload("not json") == {} and hook.parse_payload("[1]") == {}


def test_account_from_path_and_migrate_dirs(root, tmp_path):
    custom_cfg = tmp_path / "custom-cfg"
    custom_cfg.mkdir()
    home = tmp_path / "home"
    assert migrate._account_dirs(home) == (("personal", home / ".claude"),)
    (root / "config").mkdir()
    (root / "config" / "accounts.json").write_text(
        json.dumps({
            "work": {"config_dirs": [".claude-work"]},
            "client-a": {"config_dirs": [str(custom_cfg)]},
        })
    )
    assert scope.account_from_path("/home/alice/.claude-work/projects/x.jsonl") == "work"
    assert scope.account_from_path("/home/alice/.claude/projects/x.jsonl") is None
    assert scope.account_from_path(str(custom_cfg / "projects/x.jsonl")) == "client-a"
    assert migrate._account_dirs(home) == (
        ("personal", home / ".claude"),
        ("work", home / ".claude-work"),
        ("client-a", custom_cfg),
    )

    for cfg in (".claude", ".claude-work"):
        mem = home / cfg / "projects" / "-tmp-proj" / "memory"
        mem.mkdir(parents=True)
        (mem / "note.md").write_text("---\nname: note\ndescription: d\ntype: project\n---\nbody\n")
    migrate_bin = Path(__file__).resolve().parents[1] / "bin" / "kioku-migrate"
    done = subprocess.run([sys.executable, str(migrate_bin), "--home", str(home)],
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0
    assert "RESULT: PASS" in done.stdout and "2/2 pass" in done.stdout


@needs_agy
@pytest.mark.skipif(os.name == "nt", reason="adapter executes the Bash hook")
def test_agy_adapter_wraps_hook_output(root):
    store.append([problem("agy visible problem")], root)
    payload = (FIXTURES / "agy-session-start.json").read_text()
    env = {**os.environ, "KIOKU_REPO": "demo"}
    done = subprocess.run([sys.executable, str(AGY_ADAPTER), "SessionStart", str(HOOK)],
                          input=payload, text=True, capture_output=True, env=env, timeout=30)
    assert done.returncode == 0
    message = json.loads(done.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert message.startswith(report.MARKER) and "agy visible problem" in message


@needs_agy
def test_agy_adapter_fails_open_on_missing_target():
    done = subprocess.run([sys.executable, str(AGY_ADAPTER), "SessionStart", "/no/such/hook"],
                          input="{}", text=True, capture_output=True, timeout=30)
    assert done.returncode == 0 and json.loads(done.stdout) == {}


def _git(cwd, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "-C", str(cwd), *args], check=True, env=env, capture_output=True)


def test_git_warnings_behind_diverged_and_uncommitted(tmp_path):
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    a, b = tmp_path / "a", tmp_path / "b"
    _git(tmp_path, "clone", "-q", str(origin), str(a))
    store.append([problem("first")], a)
    _git(a, "add", "-A")
    _git(a, "commit", "-q", "-m", "one")
    _git(a, "push", "-q", "-u", "origin", "main")
    _git(tmp_path, "clone", "-q", str(origin), str(b))
    assert report.git_warning("kioku", a, True) is None
    store.append([problem("from b")], b)
    _git(b, "commit", "-q", "-am", "two")
    _git(b, "push", "-q")
    _git(a, "fetch", "-q")
    assert "1 commits behind origin" in report.git_warning("kioku", a, True)
    store.append([problem("from a")], a)
    assert "uncommitted lines" in report.git_warning("kioku", a, True)
    _git(a, "commit", "-q", "-am", "three")
    assert "diverged from origin (1 ahead, 1 behind)" in report.git_warning("kioku", a, True)
    assert "uncommitted" not in report.git_warning("kioku", a, True)


def test_oldest_pending_age_in_header(root):
    p = problem("aged problem")
    p["ts"] = "2025-12-31T00:00:00.000000Z"
    old = attempt(p["id"])
    old["ts"] = "2026-01-01T00:00:00.000000Z"
    store.append([p, old, attempt(p["id"])], root)
    con = index.open_index(root)
    head = report.build(con, "personal", "demo", root, None).splitlines()[0]
    assert "2 pending attempts (oldest " in head and "d)" in head


def test_python_hook_capture_and_idle_pipe(root: Path) -> None:
    capture = root / "capture"
    capture.mkdir()
    env = {**os.environ, "KIOKU_HOOK_CAPTURE_DIR": str(capture), "KIOKU_HOOK_HARNESS": "test"}
    command = [sys.executable, str(HOOK.with_suffix(".py"))]
    with subprocess.Popen(command, stdin=subprocess.PIPE, env=env) as proc:
        assert proc.wait(timeout=10) == 0
    assert not list(capture.iterdir())
    (capture / "enabled").touch()
    subprocess.run(command, input=b'{"cwd":"."}', env=env, check=True, timeout=10)
    saved, = capture.glob("test-*.json")
    assert saved.read_bytes() == b'{"cwd":"."}'


def test_account_path_case(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("KIOKU_ACCOUNT", "SIM_ACCOUNT", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(key, raising=False)
    (root / "config").mkdir()
    (root / "config/accounts.json").write_text(json.dumps({
        "work": {"paths": [str(root / "Work")], "config_dirs": [".Claude-Work"]}
    }))
    assert scope.account(str(root / "work/project")) == ("work" if os.name == "nt" else "personal")
    assert scope.account_from_path("C:/user/.claude-work/msg") == ("work" if os.name == "nt" else None)


@pytest.mark.skipif(os.name != "nt", reason="Windows command launchers")
def test_windows_launchers(root: Path) -> None:
    tools = HOOK.parents[2]
    env = {**os.environ, "PATH": os.pathsep.join(
        [str(HOOK.parent), str(tools / "circle"), os.environ["PATH"]]
    )}
    for name in ("kioku", "kioku-migrate", "kioku-recall", "circle-bisect", "kioku-hook"):
        args = [name] if name == "kioku-hook" else [name, "--help"]
        result = subprocess.run(["cmd.exe", "/d", "/c", *args], cwd=root, env=env,
                                input="{}", text=True, capture_output=True, timeout=20)
        assert result.returncode == 0, result.stderr
        assert (report.MARKER if name == "kioku-hook" else "usage:") in result.stdout


@pytest.mark.skipif(os.name != "nt", reason="Windows process creation flags")
def test_detach_keeps_a_hidden_console_on_windows(monkeypatch):
    """Windows ignores CREATE_NO_WINDOW when DETACHED_PROCESS is set.

    A detached helper has no console, so each console child it starts, such
    as git or ssh, gets a new console. The default terminal then shows that
    console as a window. The helper must own a hidden console instead.
    """
    from kioku import hook
    calls = []
    monkeypatch.setattr(hook.subprocess, "Popen", lambda *a, **kw: calls.append(kw))
    hook._detach("pass")
    flags = calls[0]["creationflags"]
    assert flags & subprocess.CREATE_NO_WINDOW
    assert flags & subprocess.CREATE_NEW_PROCESS_GROUP
    assert not flags & subprocess.DETACHED_PROCESS

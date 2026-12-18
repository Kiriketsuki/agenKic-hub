"""agy-hook-adapter.py: wrap plain output, pass JSON through, fail open."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ADAPTER = Path(__file__).resolve().parents[1] / "agy-hook-adapter.py"


def run(tmp_path, script: str, event="SessionStart", stdin=b"{}", cwd=None):
    target = tmp_path / "hook.sh"
    target.write_text(script)
    done = subprocess.run([sys.executable, str(ADAPTER), event, str(target)],
                          input=stdin, capture_output=True, cwd=cwd, timeout=30)
    assert done.returncode == 0
    return json.loads(done.stdout)


def test_plain_text_becomes_a_system_message(tmp_path):
    out = run(tmp_path, "echo '[marker] hello'\n")
    assert out == {"injectSteps": [{"systemMessage": {"systemMessage": "[marker] hello"}}]}


@pytest.mark.parametrize("event", ["PreInvocation", "PostInvocation"])
def test_other_inject_events_wrap_too(tmp_path, event):
    assert "injectSteps" in run(tmp_path, "echo hi\n", event=event)


def test_json_output_passes_through(tmp_path):
    assert run(tmp_path, "echo '{\"decision\": \"allow\"}'\n", event="PreToolUse") == {
        "decision": "allow"}


def test_plain_text_on_a_tool_event_is_dropped(tmp_path):
    assert run(tmp_path, "echo note\n", event="PostToolUse") == {}


def test_bad_bytes_on_stdin_fail_open(tmp_path):
    out = run(tmp_path, "cat >/dev/null; echo ok\n", stdin=b"\xff\xfe{")
    assert out["injectSteps"][0]["systemMessage"]["systemMessage"] == "ok"


def test_bad_bytes_on_child_stdout_fail_open(tmp_path):
    out = run(tmp_path, "printf 'a\\377b\\n'\n")
    assert out["injectSteps"][0]["systemMessage"]["systemMessage"] == "a�b"


def test_failing_child_gives_empty_object(tmp_path):
    assert run(tmp_path, "echo boom; exit 3\n") == {}


def test_missing_target_gives_empty_object():
    done = subprocess.run([sys.executable, str(ADAPTER), "SessionStart", "/no/such/hook"],
                          input=b"{}", capture_output=True, timeout=30)
    assert done.returncode == 0 and json.loads(done.stdout) == {}


def test_wrong_arguments_give_empty_object():
    done = subprocess.run([sys.executable, str(ADAPTER)], input=b"", capture_output=True,
                          timeout=30)
    assert done.returncode == 0 and json.loads(done.stdout) == {}


def test_payload_cwd_sets_working_directory(tmp_path):
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    payload = json.dumps({"cwd": str(workdir)}).encode()
    out = run(tmp_path, "pwd\n", stdin=payload)
    msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert Path(msg).resolve() == workdir.resolve()


@pytest.mark.parametrize("payload_fn", [
    lambda ws1, ws2: {"workspacePaths": [str(ws1), str(ws2)]},
    lambda ws1, ws2: {"cwd": "", "workspacePaths": ["", str(ws1), str(ws2)]},
])
def test_workspace_paths_fallback_uses_first_non_empty_entry(tmp_path, payload_fn):
    ws1 = tmp_path / "ws1"
    ws2 = tmp_path / "ws2"
    ws1.mkdir()
    ws2.mkdir()
    payload = json.dumps(payload_fn(ws1, ws2)).encode()
    out = run(tmp_path, "pwd\n", stdin=payload)
    msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert Path(msg).resolve() == ws1.resolve()


@pytest.mark.parametrize("payload_builder", [
    lambda tmp: json.dumps({"cwd": str(tmp / "missing")}).encode(),
    lambda tmp: json.dumps({"cwd": str(tmp / "not_a_dir.txt")}).encode(),
    lambda tmp: json.dumps({"cwd": 123, "workspacePaths": [None, str(tmp / "missing")]}).encode(),
    lambda _tmp: b"not-json",
])
def test_missing_or_invalid_cwd_falls_back_to_parent_cwd(tmp_path, payload_builder):
    (tmp_path / "not_a_dir.txt").write_text("x")
    caller_cwd = tmp_path / "caller"
    caller_cwd.mkdir()
    out = run(tmp_path, "pwd\n", stdin=payload_builder(tmp_path), cwd=caller_cwd)
    msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert Path(msg).resolve() == caller_cwd.resolve()


def test_timeout_kills_the_whole_process_group(tmp_path):
    marker = "40.4141"  # a sleep length that no other process uses
    target = tmp_path / "hook.sh"
    target.write_text(f"sleep {marker} &\necho partial\nsleep {marker}\n")
    env = {**os.environ, "AGY_HOOK_TIMEOUT": "1"}
    done = subprocess.run(
        [sys.executable, str(ADAPTER), "SessionStart", str(target)],
        input=b"{}",
        capture_output=True,
        timeout=30,
        env=env,
    )
    assert done.returncode == 0 and json.loads(done.stdout) == {}
    time.sleep(0.3)
    alive = subprocess.run(["pgrep", "-f", f"sleep {marker}"], capture_output=True, text=True)
    assert alive.stdout.strip() == ""


@pytest.mark.parametrize("raw_timeout", ["bad", "0", "-1", "nan", "inf"])
def test_invalid_timeout_falls_back_to_default_and_fails_open(tmp_path, raw_timeout):
    target = tmp_path / "hook.sh"
    target.write_text("sleep 0.05\necho ok\n")
    env = {**os.environ, "AGY_HOOK_TIMEOUT": raw_timeout}
    done = subprocess.run(
        [sys.executable, str(ADAPTER), "SessionStart", str(target)],
        input=b"{}",
        capture_output=True,
        timeout=30,
        env=env,
    )
    assert done.returncode == 0
    assert json.loads(done.stdout) == {
        "injectSteps": [{"systemMessage": {"systemMessage": "ok"}}]
    }


def test_invalid_timeout_on_failing_hook_fails_open(tmp_path):
    target = tmp_path / "hook.sh"
    target.write_text("echo boom; exit 3\n")
    env = {**os.environ, "AGY_HOOK_TIMEOUT": "bad"}
    done = subprocess.run(
        [sys.executable, str(ADAPTER), "SessionStart", str(target)],
        input=b"{}",
        capture_output=True,
        timeout=30,
        env=env,
    )
    assert done.returncode == 0 and json.loads(done.stdout) == {}


def test_python_target_and_extra_args_normalize_pretooluse_block(tmp_path):
    target = tmp_path / "guard.py"
    target.write_text(
        "import json, sys\n"
        "data = json.load(sys.stdin)\n"
        "if sys.argv[1] == 'bash' and 'blocked' in data['tool_input']['command'] and data['session_id'] == 'conv-1':\n"
        "    sys.stderr.write('policy block\\n')\n"
        "    sys.exit(2)\n",
        encoding="utf-8",
    )
    payload = json.dumps({
        "conversationId": "conv-1",
        "toolCall": {"name": "run_command", "args": {"CommandLine": "echo blocked"}},
    }).encode()
    done = subprocess.run(
        [sys.executable, str(ADAPTER), "PreToolUse", str(target), "bash"],
        input=payload,
        capture_output=True,
        timeout=30,
    )
    assert done.returncode == 0
    assert json.loads(done.stdout) == {"decision": "deny", "reason": "policy block"}


def test_pretooluse_claude_json_deny_and_block_translate_to_deny(tmp_path):
    out_perm = run(
        tmp_path,
        'echo \'{"hookSpecificOutput":{"permissionDecision":"deny","permissionDecisionReason":"nope"}}\'\n',
        event="PreToolUse",
    )
    assert out_perm == {"decision": "deny", "reason": "nope"}

    out_block = run(
        tmp_path,
        'echo \'{"decision":"block","reason":"stopped"}\'\n',
        event="PreToolUse",
    )
    assert out_block == {"decision": "deny", "reason": "stopped"}


def test_stop_translates_block_and_guards_continuation_loop(tmp_path):
    capture = tmp_path / "seen.json"
    script = (
        f"cat > '{capture}'\n"
        "echo '{\"decision\":\"block\",\"reason\":\"fix failing test\"}'\n"
    )
    out_first = run(
        tmp_path,
        script,
        event="Stop",
        stdin=json.dumps({"continuationActive": False}).encode(),
    )
    assert json.loads(capture.read_text())["stop_hook_active"] is False
    assert out_first == {"decision": "continue", "reason": "fix failing test"}

    out_loop = run(
        tmp_path,
        script,
        event="Stop",
        stdin=json.dumps({"continuationActive": True}).encode(),
    )
    assert json.loads(capture.read_text())["stop_hook_active"] is True
    assert out_loop == {}

    out_exit2 = run(
        tmp_path,
        "echo 'missing check' >&2; exit 2\n",
        event="Stop",
        stdin=json.dumps({"continuationActive": False}).encode(),
    )
    assert out_exit2 == {"decision": "continue", "reason": "missing check"}


@pytest.mark.parametrize("script,stderr_needle", [
    ("", None),
    ("echo note\n", "note"),
    ("echo '{}'\n", None),
    ('echo \'{"hookSpecificOutput":{"additionalContext":"note"}}\'\n', None),
    ('echo \'{"hookSpecificOutput":{"permissionDecision":"allow"}}\'\n', None),
    ('echo \'{"decision":"unknown"}\'\n', None),
])
def test_pretooluse_clean_pass_without_decision_emits_allow(tmp_path, script, stderr_needle):
    target = tmp_path / "hook.sh"
    target.write_text(script)
    done = subprocess.run(
        [sys.executable, str(ADAPTER), "PreToolUse", str(target)],
        input="{}",
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert done.returncode == 0
    assert json.loads(done.stdout) == {"decision": "allow"}
    if stderr_needle is not None:
        assert stderr_needle in done.stderr


@pytest.mark.parametrize("payload,expected", [
    (
        {"hookSpecificOutput": {"permissionDecision": "ask", "permissionDecisionReason": "confirm"}},
        {"decision": "ask", "reason": "confirm"},
    ),
    ({"permissionDecision": "ask"}, {"decision": "ask"}),
    (
        {
            "decision": "ask",
            "reason": "Requires confirmation.",
            "permissionOverrides": ["command(npm test)"],
        },
        {
            "decision": "ask",
            "reason": "Requires confirmation.",
            "permissionOverrides": ["command(npm test)"],
        },
    ),
    ({"decision": "force_ask", "reason": "Always confirm."}, {"decision": "force_ask", "reason": "Always confirm."}),
    (
        {"decision": "allow", "overwrite": {"CommandLine": "ls -la"}},
        {"decision": "allow", "overwrite": {"CommandLine": "ls -la"}},
    ),
    (
        {"hookSpecificOutput": {"additionalContext": "note"}, "permissionDecision": "deny", "reason": "blocked"},
        {"decision": "deny", "reason": "blocked"},
    ),
])
def test_pretooluse_claude_ask_and_valid_decisions(tmp_path, payload, expected):
    script = f"cat <<'JSON'\n{json.dumps(payload)}\nJSON\n"
    assert run(tmp_path, script, event="PreToolUse") == expected


def test_pretooluse_fail_open_paths_emit_allow(tmp_path):
    assert run(tmp_path, "echo boom; exit 3\n", event="PreToolUse") == {"decision": "allow"}

    missing = subprocess.run(
        [sys.executable, str(ADAPTER), "PreToolUse", "/no/such/hook"],
        input=b"{}",
        capture_output=True,
        timeout=30,
    )
    assert missing.returncode == 0 and json.loads(missing.stdout) == {"decision": "allow"}

    missing_arg = subprocess.run(
        [sys.executable, str(ADAPTER), "PreToolUse"],
        input=b"",
        capture_output=True,
        timeout=30,
    )
    assert missing_arg.returncode == 0 and json.loads(missing_arg.stdout) == {"decision": "allow"}

    marker = "40.4242"
    target = tmp_path / "slow.sh"
    target.write_text(f"sleep {marker} &\nsleep {marker}\n")
    timed_out = subprocess.run(
        [sys.executable, str(ADAPTER), "PreToolUse", str(target)],
        input=b"{}",
        capture_output=True,
        timeout=30,
        env={**os.environ, "AGY_HOOK_TIMEOUT": "1"},
    )
    assert timed_out.returncode == 0 and json.loads(timed_out.stdout) == {"decision": "allow"}
    time.sleep(0.3)
    alive = subprocess.run(["pgrep", "-f", f"sleep {marker}"], capture_output=True, text=True)
    assert alive.stdout.strip() == ""


def test_main_exception_fail_open_respects_event(monkeypatch, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location("agy_hook_adapter", ADAPTER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    def boom(_argv):
        raise RuntimeError("unexpected failure")

    monkeypatch.setattr(module, "run", boom)

    monkeypatch.setattr(sys, "argv", [str(ADAPTER), "PreToolUse", "hook.sh"])
    assert module.main() == 0
    assert json.loads(capsys.readouterr().out) == {"decision": "allow"}

    monkeypatch.setattr(sys, "argv", [str(ADAPTER), "SessionStart", "hook.sh"])
    assert module.main() == 0
    assert json.loads(capsys.readouterr().out) == {}

"""agy-hook-adapter.py: wrap plain output, pass JSON through, fail open."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ADAPTER = Path(__file__).resolve().parents[1] / "agy-hook-adapter.py"


def run(tmp_path, script: str, event="SessionStart", stdin=b"{}"):
    target = tmp_path / "hook.sh"
    target.write_text(script)
    done = subprocess.run([sys.executable, str(ADAPTER), event, str(target)],
                          input=stdin, capture_output=True, timeout=30)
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


def test_timeout_kills_the_whole_process_group(tmp_path):
    marker = "40.4141"  # a sleep length that no other process uses
    target = tmp_path / "hook.sh"
    target.write_text(f"sleep {marker} &\necho partial\nsleep {marker}\n")
    env = {**os.environ, "AGY_HOOK_TIMEOUT": "1"}
    done = subprocess.run([sys.executable, str(ADAPTER), "SessionStart", str(target)],
                          input=b"{}", capture_output=True, timeout=30, env=env)
    assert done.returncode == 0 and json.loads(done.stdout) == {}
    time.sleep(0.3)
    alive = subprocess.run(["pgrep", "-f", f"sleep {marker}"], capture_output=True, text=True)
    assert alive.stdout.strip() == ""

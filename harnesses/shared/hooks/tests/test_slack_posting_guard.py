import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "slack-posting-guard.py"
CHANNEL = "C0CP8Q5FX7D"


def run_hook(name: str, arguments: dict, **extra: str) -> subprocess.CompletedProcess:
    event = {"tool_name": name, "tool_input": arguments, **extra}
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.mark.parametrize(
    "name,arguments,extra",
    [
        ("mcp__codex_apps__slack_slack_send_message", {"channel_id": CHANNEL}, {}),
        (
            "mcp__codex_apps__slack_slack_send_message",
            {"channel_id": CHANNEL, "thread_ts": "123.4", "draft_id": "draft"},
            {"parent_tool_use_id": "exec"},
        ),
        ("mcp__slack__slack_post_message", {"channel": CHANNEL}, {}),
        ("mcp__plugin_slack_slack__slack_reply_to_thread", {"channel": CHANNEL}, {}),
        ("mcp__codex_apps__slack_slack_schedule_message", {"channel_id": CHANNEL}, {}),
        ("mcp__codex_apps__slack_slack_complete_file_upload", {"channel_id": CHANNEL}, {}),
        ("mcp__codex_apps__slack_slack_send_message_draft", {"channel_id": CHANNEL}, {}),
    ],
)
def test_denies_registered_writes(name: str, arguments: dict, extra: dict) -> None:
    entry = subprocess.check_output([sys.executable, str(GUARD), "--entry"], text=True)
    assert re.search(json.loads(entry)["matcher"], name)
    result = run_hook(name, arguments, **extra)
    assert result.returncode == 2
    assert CHANNEL in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("mcp__slack__slack_get_thread_replies", {"channel_id": CHANNEL}),
        ("mcp__slack__slack_send_message", {"channel_id": "C0CHV835YPM", "message": CHANNEL}),
        ("mcp__slack__slack_send_message", {"channel_id": "U123", "thread_ts": "123.4"}),
        ("mcp__codex_apps__slack_slack_complete_file_upload", {"file_id": "F123"}),
        ("functions.exec", {"code": "/* Slack read of C0CP8Q5FX7D */"}),
    ],
)
def test_preserves_other_calls(name: str, arguments: dict) -> None:
    assert run_hook(name, arguments).returncode == 0


def test_write_with_missing_destination() -> None:
    assert run_hook("mcp__slack__slack_send_message", {"draft_id": "only"}).returncode == 2

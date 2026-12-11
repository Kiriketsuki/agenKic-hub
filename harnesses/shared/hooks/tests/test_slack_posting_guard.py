import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "slack-posting-guard.py"
BLOCKED_CHANNEL = "C0EXAMPLE01"
ALLOWED_CHANNEL = "C0ALLOWED02"


def run_hook(
    name: str,
    arguments: dict,
    *,
    blocked_channels: str | None = BLOCKED_CHANNEL,
    block_reason: str | None = None,
    **extra: str,
) -> subprocess.CompletedProcess:
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"SLACK_BLOCKED_CHANNELS", "SLACK_BLOCK_REASON"}
    }
    if blocked_channels is not None:
        env["SLACK_BLOCKED_CHANNELS"] = blocked_channels
    if block_reason is not None:
        env["SLACK_BLOCK_REASON"] = block_reason
    event = {"tool_name": name, "tool_input": arguments, **extra}
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


@pytest.mark.parametrize(
    "name,arguments,extra",
    [
        ("mcp__codex_apps__slack_slack_send_message", {"channel_id": BLOCKED_CHANNEL}, {}),
        (
            "mcp__codex_apps__slack_slack_send_message",
            {"channel_id": BLOCKED_CHANNEL, "thread_ts": "123.4", "draft_id": "draft"},
            {"parent_tool_use_id": "exec"},
        ),
        ("mcp__slack__slack_post_message", {"channel": BLOCKED_CHANNEL}, {}),
        ("mcp__plugin_slack_slack__slack_reply_to_thread", {"channel": BLOCKED_CHANNEL}, {}),
        ("mcp__codex_apps__slack_slack_schedule_message", {"channel_id": BLOCKED_CHANNEL}, {}),
        ("mcp__codex_apps__slack_slack_complete_file_upload", {"channel_id": BLOCKED_CHANNEL}, {}),
        ("mcp__codex_apps__slack_slack_send_message_draft", {"channel_id": BLOCKED_CHANNEL}, {}),
    ],
)
def test_denies_registered_writes(name: str, arguments: dict, extra: dict) -> None:
    entry = subprocess.check_output([sys.executable, str(GUARD), "--entry"], text=True)
    assert re.search(json.loads(entry)["matcher"], name)
    result = run_hook(
        name,
        arguments,
        blocked_channels=f"{BLOCKED_CHANNEL}, C0EXAMPLE99",
        **extra,
    )
    assert result.returncode == 2
    assert BLOCKED_CHANNEL in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("mcp__slack__slack_get_thread_replies", {"channel_id": BLOCKED_CHANNEL}),
        ("mcp__slack__slack_send_message", {"channel_id": ALLOWED_CHANNEL, "message": BLOCKED_CHANNEL}),
        ("mcp__slack__slack_send_message", {"channel_id": "U123", "thread_ts": "123.4"}),
        ("mcp__codex_apps__slack_slack_complete_file_upload", {"file_id": "F123"}),
        ("functions.exec", {"code": f"/* Slack read of {BLOCKED_CHANNEL} */"}),
    ],
)
def test_preserves_other_calls(name: str, arguments: dict) -> None:
    assert run_hook(name, arguments).returncode == 0


def test_write_with_missing_destination() -> None:
    assert run_hook("mcp__slack__slack_send_message", {"draft_id": "only"}).returncode == 2


@pytest.mark.parametrize("blocked_channels", [None, "", " , "])
def test_unset_or_empty_env_fails_open(blocked_channels: str | None) -> None:
    result = run_hook(
        "mcp__codex_apps__slack_slack_send_message",
        {"channel_id": BLOCKED_CHANNEL},
        blocked_channels=blocked_channels,
    )
    assert result.returncode == 0
    assert not result.stderr


def test_custom_block_reason() -> None:
    result = run_hook(
        "mcp__slack__slack_send_message",
        {"channel_id": BLOCKED_CHANNEL},
        block_reason="Posting to {channel} requires approval.",
    )
    assert result.returncode == 2
    assert result.stderr.strip() == f"Posting to {BLOCKED_CHANNEL} requires approval."

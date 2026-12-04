"""Block Slack message writes to the AutoConnect requirements channel."""

import argparse
import json
import sys
from pathlib import Path

CHANNEL = "C0CP8Q5FX7D"
FILE_UPLOAD_TOOL = "slack_complete_file_upload"
WRITE_TOOLS = frozenset(
    {
        FILE_UPLOAD_TOOL,
        "slack_send_message",
        "slack_send_message_draft",
        "slack_schedule_message",
        "slack_post_message",
        "slack_reply_to_thread",
    }
)
DESTINATION_FIELDS = ("channel_id", "channel", "conversation_id")
REASON = f"Slack posting to {CHANNEL} is reserved for Rigo. Use the team channel."


def registration() -> dict:
    python = "py -3" if sys.platform == "win32" else f'"{Path(sys.executable).as_posix()}"'
    return {
        "matcher": "^mcp__.*__(slack_)?(" + "|".join(sorted(WRITE_TOOLS)) + ")$",
        "hooks": [
            {
                "type": "command",
                "command": f'{python} "{Path(__file__).resolve().as_posix()}"',
                "timeout": 5,
            }
        ],
    }


def block(reason: str) -> int:
    sys.stderr.write(reason + "\n")
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entry", action="store_true", help="Print the PreToolUse entry.")
    if parser.parse_args().entry:
        sys.stdout.write(json.dumps(registration(), indent=2) + "\n")
        return 0

    try:
        event = json.load(sys.stdin)
    except (ValueError, UnicodeError):
        return block("Slack guard could not read the hook input.")

    if not isinstance(event, dict):
        return block("Slack guard expected a hook input object.")
    name = event.get("tool_name", "")
    if not isinstance(name, str) or not name.startswith("mcp__"):
        return 0
    method = name.rsplit("__", 1)[-1]
    if method not in WRITE_TOOLS:
        method = method.removeprefix("slack_")
    if method not in WRITE_TOOLS:
        return 0

    arguments = event.get("tool_input")
    if not isinstance(arguments, dict):
        return block("Slack guard could not read the message destination.")
    destinations = [arguments.get(field) for field in DESTINATION_FIELDS]
    if CHANNEL in destinations:
        return block(REASON)
    if method == FILE_UPLOAD_TOOL and all(value is None for value in destinations):
        return 0
    if not any(isinstance(value, str) and value.strip() for value in destinations):
        return block("Slack guard requires a message destination.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

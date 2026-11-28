#!/usr/bin/env python3
"""Run a plain-text hook script for Antigravity (agy) and wrap its output.

Usage: agy-hook-adapter.py EVENT TARGET

agy sends a camelCase JSON payload on stdin and expects one JSON object on
stdout. For SessionStart, PreInvocation and PostInvocation, the adapter wraps
plain target stdout as an injectSteps system message. A target that already
prints a JSON object passes through.

The adapter fails open. On any error, including bytes that are not UTF-8, it
prints {} and exits 0, so a broken hook never blocks a session. The target
gets 15 seconds, so the adapter ends inside the 20 second timeout that the
example hooks.json gives it. Reference:
antigravity-cli/builtin/skills/agy-customizations/docs/hooks.md.
"""

import json
import subprocess
import sys
from pathlib import Path

INJECT_EVENTS = {"SessionStart", "PreInvocation", "PostInvocation"}
TIMEOUT_SECONDS = 15


def wrap(event: str, stdout: str) -> dict:
    text = stdout.strip()
    if not text:
        return {}
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except ValueError:
        pass
    if event not in INJECT_EVENTS:
        print(text, file=sys.stderr)
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


def run(argv: list[str]) -> dict:
    if len(argv) != 3:
        print("usage: agy-hook-adapter.py EVENT TARGET", file=sys.stderr)
        return {}
    event, target = argv[1], str(Path(argv[2]).expanduser())
    payload = sys.stdin.buffer.read()
    done = subprocess.run(["bash", target], input=payload, capture_output=True,
                          timeout=TIMEOUT_SECONDS)
    stderr = done.stderr.decode("utf-8", errors="replace").rstrip()
    if stderr:
        print(stderr, file=sys.stderr)
    if done.returncode != 0:
        return {}
    return wrap(event, done.stdout.decode("utf-8", errors="replace"))


def main() -> int:
    try:
        result = run(sys.argv)
    except Exception as error:  # noqa: BLE001 - the adapter must fail open
        print(f"agy hook adapter: {type(error).__name__}: {error}", file=sys.stderr)
        result = {}
    try:
        print(json.dumps(result))
    except Exception:  # noqa: BLE001
        print("{}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

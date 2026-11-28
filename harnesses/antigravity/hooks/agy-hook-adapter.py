#!/usr/bin/env python3
"""Run a plain-text hook script for Antigravity (agy) and wrap its output.

Usage: agy-hook-adapter.py EVENT TARGET

agy sends a camelCase JSON payload on stdin and expects one JSON object on
stdout. For SessionStart and PreInvocation, the adapter wraps plain target
stdout as an injectSteps system message. A target that already prints a JSON
object passes through. The adapter fails open: on any error it prints {} and
exits 0, so a broken hook never blocks a session. Reference:
antigravity-cli/builtin/skills/agy-customizations/docs/hooks.md.
"""

import json
import subprocess
import sys
from pathlib import Path

INJECT_EVENTS = {"SessionStart", "PreInvocation", "PostInvocation"}
TIMEOUT_SECONDS = 20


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


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: agy-hook-adapter.py EVENT TARGET", file=sys.stderr)
        print("{}")
        return 0
    event, target = sys.argv[1], str(Path(sys.argv[2]).expanduser())
    payload = sys.stdin.read()
    try:
        done = subprocess.run(["bash", target], input=payload, text=True,
                              capture_output=True, timeout=TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"agy hook adapter: {error}", file=sys.stderr)
        print("{}")
        return 0
    if done.stderr.strip():
        print(done.stderr.rstrip(), file=sys.stderr)
    print(json.dumps(wrap(event, done.stdout) if done.returncode == 0 else {}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

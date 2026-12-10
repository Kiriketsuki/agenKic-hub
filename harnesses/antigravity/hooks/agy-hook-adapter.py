#!/usr/bin/env python3
"""Run a plain-text hook script for Antigravity (agy) and wrap its output.

Usage: agy-hook-adapter.py EVENT TARGET

agy sends a camelCase JSON payload on stdin and expects one JSON object on
stdout. For SessionStart, PreInvocation and PostInvocation, the adapter wraps
plain target stdout as an injectSteps system message. A target that already
prints a JSON object passes through.

The adapter fails open. On any error, including bytes that are not UTF-8, it
prints {} and exits 0, so a broken hook never blocks a session. The target
gets 15 seconds (AGY_HOOK_TIMEOUT), so the adapter ends inside the 20 second
timeout that the example hooks.json gives it. On a timeout the adapter kills
the whole process group of the target. Reference:
antigravity-cli/builtin/skills/agy-customizations/docs/hooks.md.
"""

from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import sys
from pathlib import Path

INJECT_EVENTS = {"SessionStart", "PreInvocation", "PostInvocation"}
DEFAULT_TIMEOUT_SECONDS = 15.0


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


def payload_cwd(payload: bytes | str) -> str | None:
    """Return non-empty cwd from JSON payload, else first non-empty workspacePaths entry."""
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    cwd = data.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return cwd
    paths = data.get("workspacePaths")
    if isinstance(paths, list):
        for item in paths:
            if isinstance(item, str) and item.strip():
                return item
    return None


def parse_timeout() -> float:
    """Return AGY_HOOK_TIMEOUT in seconds, or 15.0 when missing or invalid."""
    raw = os.environ.get("AGY_HOOK_TIMEOUT", "")
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    if not math.isfinite(value) or value <= 0:
        return DEFAULT_TIMEOUT_SECONDS
    return value


def kill_group(proc: subprocess.Popen) -> None:
    """Kill the target process group and drain its pipes."""
    if hasattr(os, "killpg"):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            try:
                proc.kill()
            except OSError:
                pass
    else:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        try:
            proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            pass


def run(argv: list[str]) -> dict:
    if len(argv) != 3:
        print("usage: agy-hook-adapter.py EVENT TARGET", file=sys.stderr)
        return {}
    event, target = argv[1], str(Path(argv[2]).expanduser())
    payload = sys.stdin.buffer.read()
    timeout = parse_timeout()
    candidate = payload_cwd(payload)
    kwargs = {"cwd": candidate} if candidate and os.path.isdir(candidate) else {}
    # A new session makes the target the leader of its own process group, so a
    # timeout can kill the target and every process it started.
    proc = subprocess.Popen(
        ["bash", target],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        **kwargs,
    )
    try:
        out, err = proc.communicate(payload, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        print(
            f"agy hook adapter: {target} ran over {timeout} s, killed",
            file=sys.stderr,
        )
        return {}
    stderr = err.decode("utf-8", errors="replace").rstrip()
    if stderr:
        print(stderr, file=sys.stderr)
    if proc.returncode != 0:
        return {}
    return wrap(event, out.decode("utf-8", errors="replace"))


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

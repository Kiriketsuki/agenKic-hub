#!/usr/bin/env python3
"""Run a hook script for Antigravity (agy) and translate its input and output.

Usage: agy-hook-adapter.py EVENT TARGET [ARGS...]

agy sends a camelCase JSON payload on stdin and expects one JSON object on
stdout.
- SessionStart, PreInvocation, PostInvocation: plain target stdout wraps as an
  injectSteps systemMessage; JSON objects pass through.
- PreToolUse: normalizes toolCall args into tool_input/tool_name/session_id,
  translates exit 2, permissionDecision=="deny", or decision=="block" into
  {"decision": "deny", "reason": "..."}, translates permissionDecision=="ask"
  into {"decision": "ask", ...}, passes through valid PreToolUse decisions,
  and returns {"decision": "allow"} on clean pass or fail-open.
- Stop: sets stop_hook_active from continuationActive, translates
  decision=="block" (or exit 2) into {"decision": "continue", "reason": "..."}
  only when continuationActive is false, and returns {} when already continuing.

The adapter fails open on unexpected errors, non-UTF-8 bytes, missing targets,
and timeouts. Reference: agy-customizations/docs/hooks.md.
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
VALID_PRETOOL_DECISIONS = {"allow", "deny", "ask", "force_ask"}
DEFAULT_TIMEOUT_SECONDS = 15.0


def fail_open(event: str) -> dict:
    """Return the fail-open response required by Antigravity for an event."""
    if event == "PreToolUse":
        return {"decision": "allow"}
    return {}


def parse_json_dict(text: str | bytes) -> dict | None:
    try:
        value = json.loads(text)
    except (ValueError, TypeError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def prepare_payload(event: str, payload: bytes) -> tuple[bytes, dict | None]:
    """Normalize Antigravity camelCase fields while keeping original payload keys."""
    data = parse_json_dict(payload)
    if data is None:
        return payload, None

    normalized = dict(data)
    if not normalized.get("session_id") and isinstance(normalized.get("conversationId"), str):
        if normalized["conversationId"].strip():
            normalized["session_id"] = normalized["conversationId"]

    if event in {"PreToolUse", "PostToolUse"} and "tool_input" not in normalized:
        tool_call = normalized.get("toolCall")
        if isinstance(tool_call, dict):
            if "tool_name" not in normalized and isinstance(tool_call.get("name"), str):
                normalized["tool_name"] = tool_call["name"]
            raw_args = tool_call.get("args")
            args = dict(raw_args) if isinstance(raw_args, dict) else {}
            if "command" not in args:
                cmd_val = args.get("CommandLine") or args.get("cmd")
                if isinstance(cmd_val, str):
                    args["command"] = cmd_val
            if "file_path" not in args:
                file_val = args.get("AbsolutePath") or args.get("TargetFile") or args.get("filePath")
                if isinstance(file_val, str):
                    args["file_path"] = file_val
            normalized["tool_input"] = args

    if event == "Stop" and "stop_hook_active" not in normalized and "continuationActive" in normalized:
        normalized["stop_hook_active"] = bool(normalized.get("continuationActive"))

    return json.dumps(normalized).encode("utf-8"), data


def _deny_reason(value: dict, fallback: str) -> str:
    specific = value.get("hookSpecificOutput")
    if isinstance(specific, dict):
        reason = specific.get("permissionDecisionReason") or specific.get("reason")
        if isinstance(reason, str) and reason.strip():
            return reason.strip()
    reason = value.get("reason")
    if isinstance(reason, str) and reason.strip():
        return reason.strip()
    return fallback


def wrap(
    event: str,
    stdout: str,
    returncode: int = 0,
    stderr: str = "",
    payload_data: dict | None = None,
) -> dict:
    text = stdout.strip()
    value = parse_json_dict(text) if text else None

    if event == "PreToolUse":
        if returncode == 2:
            reason = (value and _deny_reason(value, "")) or stderr.strip() or text or "Blocked by hook."
            return {"decision": "deny", "reason": reason}
        if returncode != 0:
            return fail_open(event)
        if value is not None:
            specific = value.get("hookSpecificOutput")
            perm = (
                (specific.get("permissionDecision") if isinstance(specific, dict) else None)
                or value.get("permissionDecision")
            )
            if perm == "deny" or value.get("decision") == "block":
                return {
                    "decision": "deny",
                    "reason": _deny_reason(value, stderr.strip() or "Blocked by hook."),
                }
            if perm == "ask":
                reason = _deny_reason(value, "")
                response = {"decision": "ask"}
                if reason:
                    response["reason"] = reason
                return response
            if value.get("decision") in VALID_PRETOOL_DECISIONS:
                return value
            return {"decision": "allow"}
        if text:
            print(text, file=sys.stderr)
        return {"decision": "allow"}

    if event == "Stop":
        continuing = bool((payload_data or {}).get("continuationActive"))
        if returncode == 2:
            if continuing:
                return {}
            reason = (value and _deny_reason(value, "")) or stderr.strip() or text or "Blocked by stop hook."
            return {"decision": "continue", "reason": reason}
        if returncode != 0:
            return {}
        if value is not None:
            decision = value.get("decision")
            if decision in {"block", "continue"}:
                if continuing:
                    return {}
                return {
                    "decision": "continue",
                    "reason": _deny_reason(value, stderr.strip() or "Blocked by stop hook."),
                }
            return value
        if text:
            print(text, file=sys.stderr)
        return {}

    if returncode != 0:
        return {}
    if value is not None:
        return value
    if not text:
        return {}
    if event not in INJECT_EVENTS:
        print(text, file=sys.stderr)
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


def payload_cwd(payload: bytes | str) -> str | None:
    """Return non-empty cwd from JSON payload, else first non-empty workspacePaths entry."""
    data = parse_json_dict(payload)
    if data is None:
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


def target_command(target: str, extra_args: list[str]) -> list[str]:
    """Run .py scripts with Python and all other targets with bash."""
    if target.lower().endswith(".py"):
        return [sys.executable, target, *extra_args]
    return ["bash", target, *extra_args]


def run(argv: list[str]) -> dict:
    event = argv[1] if len(argv) > 1 else ""
    if len(argv) < 3:
        print("usage: agy-hook-adapter.py EVENT TARGET [ARGS...]", file=sys.stderr)
        return fail_open(event)
    target, extra_args = str(Path(argv[2]).expanduser()), argv[3:]
    if not os.path.isfile(target):
        return fail_open(event)
    raw_payload = sys.stdin.buffer.read()
    child_stdin, payload_data = prepare_payload(event, raw_payload)
    timeout = parse_timeout()
    candidate = payload_cwd(raw_payload)
    kwargs = {"cwd": candidate} if candidate and os.path.isdir(candidate) else {}
    # A new session makes the target the leader of its own process group, so a
    # timeout can kill the target and every process it started.
    proc = subprocess.Popen(
        target_command(target, extra_args),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        **kwargs,
    )
    try:
        out, err = proc.communicate(child_stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        print(
            f"agy hook adapter: {target} ran over {timeout} s, killed",
            file=sys.stderr,
        )
        return fail_open(event)
    stderr = err.decode("utf-8", errors="replace").rstrip()
    if stderr:
        print(stderr, file=sys.stderr)
    return wrap(
        event,
        out.decode("utf-8", errors="replace"),
        returncode=proc.returncode,
        stderr=stderr,
        payload_data=payload_data,
    )


def main() -> int:
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        result = run(sys.argv)
    except Exception as error:  # noqa: BLE001 - the adapter must fail open
        print(f"agy hook adapter: {type(error).__name__}: {error}", file=sys.stderr)
        result = fail_open(event)
    try:
        print(json.dumps(result))
    except Exception:  # noqa: BLE001
        print(json.dumps(fail_open(event)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

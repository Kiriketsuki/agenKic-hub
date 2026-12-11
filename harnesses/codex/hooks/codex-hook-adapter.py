#!/usr/bin/env python3
"""Normalize Codex input and emit at most one hook JSON object."""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT_SECONDS = float(os.environ.get("CODEX_HOOK_TIMEOUT", "15"))


def object_output(text: str) -> dict | None:
    try:
        value = json.loads(text)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    if "hookSpecificOutput" in value:
        specific = value["hookSpecificOutput"]
        if specific is None:
            return {
                key: item for key, item in value.items() if key != "hookSpecificOutput"
            }
        if not isinstance(specific, dict):
            diagnostic("Hook output has a non-object hookSpecificOutput field.")
            return None
    return value


def diagnostic(text: str) -> None:
    if text.strip():
        print(text.rstrip(), file=sys.stderr)


def context_output(event: str, text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def input_values(envelope: dict) -> dict:
    value = next(
        (
            envelope[key]
            for key in ("tool_input", "input", "toolInput")
            if envelope.get(key) is not None
        ),
        envelope,
    )
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        parsed = object_output(value)
        if parsed is not None:
            return parsed
        return {"patch": value} if "*** Begin Patch" in value else {"command": value}
    raise ValueError("Hook tool input must be an object or a string.")


def working_directory(envelope: dict, values: dict) -> str:
    base = envelope.get("cwd") or os.getcwd()
    directory = values.get("workdir") or values.get("cwd") or base
    return Path(os.path.abspath(os.path.join(base, directory))).as_posix()


def bash_executable(windows: bool | None = None) -> Path:
    override = os.environ.get("CODEX_GIT_BASH")
    if override:
        if not Path(override).is_file():
            raise FileNotFoundError(f"CODEX_GIT_BASH does not exist: {override}")
        return Path(override)
    if windows is None:
        windows = os.name == "nt"
    if not windows:
        executable = shutil.which("bash")
        if executable:
            return Path(executable)
        raise FileNotFoundError("Bash is required for the shared vault hooks.")
    git = shutil.which("git")
    roots = [Path(git).parent.parent] if git else []
    roots += [
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git",
        Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs/Git",
    ]
    for root in roots:
        for relative in ("bin/bash.exe", "usr/bin/bash.exe"):
            candidate = root / relative
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(
        "Git Bash is required. Install Git for Windows or set CODEX_GIT_BASH."
    )


def vault_root() -> Path | None:
    """Return the vault root for the shared Claude hooks, or None.

    CODEX_VAULT_ROOT wins when it is set. Otherwise the adapter walks up from
    its real path to the first directory that holds CODEX_VAULT_MARKER
    (default ".obsidian"). A machine with no matching directory gets None, and
    the target hooks use their own fallback.
    """
    env = os.environ.get("CODEX_VAULT_ROOT")
    if env:
        return Path(env)
    marker = os.environ.get("CODEX_VAULT_MARKER", ".obsidian")
    if not marker:
        return None
    for parent in Path(__file__).resolve().parents:
        if (parent / marker).exists():
            return parent
    return None


def run_target(target: str, envelope: dict, cwd: str) -> subprocess.CompletedProcess:
    if not Path(target).is_file():
        raise FileNotFoundError(f"Hook target does not exist: {target}")
    bash = bash_executable()
    environment = dict(os.environ)
    root = vault_root()
    if root is not None:
        environment["CODEX_VAULT_ROOT"] = root.as_posix()
    with tempfile.TemporaryDirectory(prefix="codex-hook-") as temporary:
        if os.name == "nt":
            root = bash.parent.parent
            if root.name == "usr":
                root = root.parent
            for name in ("python", "python3"):
                shim = Path(temporary) / name
                shim.write_text(
                    "#!/bin/sh\nexec "
                    + shlex.quote(Path(sys.executable).as_posix())
                    + ' "$@"\n'
                )
                shim.chmod(0o755)
            environment["HOME"] = Path.home().as_posix()
            paths = [
                temporary,
                str(root / "usr/bin"),
                str(bash.parent),
                environment.get("PATH", ""),
            ]
            environment["PATH"] = os.pathsep.join(paths)
        return subprocess.run(
            [str(bash), Path(target).as_posix()],
            input=json.dumps(envelope),
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            cwd=cwd,
            env=environment,
            timeout=TIMEOUT_SECONDS,
        )


def command_hook(target: str, envelope: dict, values: dict, cwd: str) -> int:
    command = values.get("command") or values.get("cmd")
    if not command:
        return 0
    if not isinstance(command, str):
        raise ValueError("Hook command must be a string.")
    payload = {**envelope, "cwd": cwd, "tool_input": {**values, "command": command}}
    result = run_target(target, payload, cwd)
    if result.returncode == 2:
        reason = "\n".join(
            s.strip() for s in (result.stderr, result.stdout) if s.strip()
        )
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason
                        or "A guard hook blocked this command.",
                    }
                }
            )
        )
        return 0
    diagnostic(result.stderr)
    output = object_output(result.stdout)
    if result.returncode == 0 and output is not None:
        specific = output.get("hookSpecificOutput", {})
        if (
            specific.get("permissionDecision") == "allow"
            and "updatedInput" not in specific
        ):
            # Codex requires updatedInput when a hook explicitly allows a call.
            output = {
                **output,
                "hookSpecificOutput": {**specific, "updatedInput": values},
            }
        print(json.dumps(output))
    else:
        diagnostic(result.stdout)
    return result.returncode


def edit_paths(envelope: dict, values: dict, cwd: str) -> tuple[str, ...]:
    file_path = (
        values.get("file_path") or values.get("filePath") or envelope.get("file_path")
    )
    if file_path:
        names = [file_path]
    else:
        patch = values.get("patch") or values.get("command") or values.get("cmd") or ""
        if not isinstance(patch, str):
            raise ValueError("Hook patch must be a string.")
        names = re.findall(
            r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$",
            patch,
            re.MULTILINE,
        )
    return tuple(
        dict.fromkeys(
            Path(os.path.abspath(os.path.join(cwd, name))).as_posix() for name in names
        )
    )


def merge_edit_output(outputs: list[dict]) -> dict | None:
    if not outputs:
        return None
    if len(outputs) == 1:
        return outputs[0]
    contexts = [
        str(output.get("hookSpecificOutput", {}).get("additionalContext", ""))
        for output in outputs
    ]
    messages = [str(output.get("systemMessage", "")) for output in outputs]
    merged = {
        key: value
        for output in outputs
        for key, value in output.items()
        if key not in {"hookSpecificOutput", "systemMessage"}
    }
    specifics = {
        key: value
        for output in outputs
        for key, value in output.get("hookSpecificOutput", {}).items()
    }
    if any(contexts):
        specifics["additionalContext"] = "\n".join(text for text in contexts if text)
    if specifics:
        merged["hookSpecificOutput"] = {**specifics, "hookEventName": "PostToolUse"}
    if any(messages):
        merged["systemMessage"] = "\n".join(text for text in messages if text)
    blocked = [output for output in outputs if output.get("decision") == "block"]
    if blocked:
        merged.update(
            decision="block",
            reason="\n".join(str(o.get("reason", "")) for o in blocked),
        )
    stopped = [output for output in outputs if output.get("continue") is False]
    if stopped:
        merged.update(
            {
                "continue": False,
                "stopReason": "\n".join(str(o.get("stopReason", "")) for o in stopped),
            }
        )
    return merged


def edit_hook(target: str, envelope: dict, values: dict, cwd: str) -> int:
    outputs = []
    exit_code = 0
    for file_path in edit_paths(envelope, values, cwd):
        payload = {
            **envelope,
            "cwd": cwd,
            "tool_input": {**values, "file_path": file_path},
        }
        result = run_target(target, payload, cwd)
        diagnostic(result.stderr)
        if result.returncode:
            diagnostic(result.stdout)
            if result.returncode == 2 or exit_code == 0:
                exit_code = result.returncode
            continue
        output = object_output(result.stdout)
        if output is None:
            diagnostic(result.stdout)
        else:
            outputs.append(output)
    merged = merge_edit_output(outputs)
    if merged is not None:
        print(json.dumps(merged))
    return exit_code


def lifecycle_hook(event: str, target: str, envelope: dict, cwd: str) -> int:
    result = run_target(target, envelope, cwd)
    diagnostic(result.stderr)
    if result.returncode:
        diagnostic(result.stdout)
        return result.returncode
    output = object_output(result.stdout)
    if output is not None:
        print(json.dumps(output))
    elif event == "SessionStart" and result.returncode == 0 and result.stdout.strip():
        print(json.dumps(context_output(event, result.stdout.strip())))
    else:
        diagnostic(result.stdout)
    return result.returncode


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in {
        "PreToolUse",
        "PostToolUse",
        "SessionStart",
        "Stop",
    }:
        diagnostic("Usage: codex-hook-adapter.py EVENT TARGET")
        return 1
    event, target = sys.argv[1:]
    try:
        envelope = json.load(sys.stdin)
        if not isinstance(envelope, dict):
            raise ValueError("Hook payload must be a JSON object.")
        values = input_values(envelope)
        cwd = working_directory(envelope, values)
        if event == "PreToolUse":
            return command_hook(target, envelope, values, cwd)
        if event == "PostToolUse":
            return edit_hook(target, envelope, values, cwd)
        return lifecycle_hook(event, target, envelope, cwd)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        diagnostic(f"Codex hook adapter: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Reduce a passing Git diff to a 1-minimal patch in a detached worktree."""

import argparse
import json
import os
import re
import signal
import subprocess
import tempfile
from collections.abc import Callable
from functools import cache
from pathlib import Path

Subset = tuple[int, ...]
Hunk = tuple[bytes, bytes]


def git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root, input=data)


def parse(diff: bytes) -> list[Hunk]:
    hunks = []
    for file in re.split(rb"(?m)(?=^diff --git )", diff):
        if not file:
            continue
        header, *parts = re.split(rb"(?m)(?=^@@ -)", file)
        # Keep binary patches, empty files and mode-only changes atomic.
        hunks.extend((header, part) for part in parts or [b""])
    return hunks


def render(hunks: list[Hunk], subset: Subset) -> bytes:
    chunks = []
    previous = None
    for i in subset:
        header, body = hunks[i]
        if header != previous:
            chunks.append(header)
            previous = header
        chunks.append(body)
    return b"".join(chunks)


def ddmin(full: Subset, passes: Callable[[Subset], bool]) -> Subset:
    # Probe one half per split. Only a passing singleton proves this shortcut.
    probe = full
    while len(probe) > 1:
        mid = len(probe) // 2
        probe = probe[:mid] if passes(probe[:mid]) else probe[mid:]
    if passes(probe):
        return probe

    if not passes(full):
        raise ValueError("The full patch failed verification")
    current = full
    n = 2
    while len(current) > 1:
        size = len(current)
        bounds = [(i * size // n, (i + 1) * size // n) for i in range(n)]
        for a, b in bounds:
            if passes(current[a:b]):
                current = current[a:b]
                n = 2
                break
        else:
            for a, b in bounds:
                rest = current[:a] + current[b:]
                if passes(rest):
                    current = rest
                    n = max(2, n - 1)
                    break
            else:
                if n == size:
                    break
                n = min(size, 2 * n)
    return current


def verify(tree: Path, cmd: str, timeout: int) -> bool:
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
             if os.name == "nt" else {"start_new_session": True})
    with subprocess.Popen(
        cmd,
        cwd=tree,
        shell=True,
        **group,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            return proc.wait(timeout) == 0
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=10, check=True,
                    )
                except (OSError, subprocess.SubprocessError):
                    proc.kill()
            else:
                os.killpg(proc.pid, signal.SIGKILL)
            raise ValueError("Verification timed out") from None


def minimize(
    tree: Path, base: str, candidate: str, args: argparse.Namespace, hunks: list[Hunk]
) -> tuple[Subset, int]:
    calls = 0

    def check(ref: str, patch: bytes = b"", *, expect_pass: bool = True) -> bool:
        nonlocal calls
        for _ in range(args.runs):
            git(tree, "clean", "-ffdxq")
            git(tree, "checkout", "-qf", "--detach", ref)
            if patch:
                try:
                    git(tree, "apply", "--check", data=patch)
                except subprocess.CalledProcessError:
                    return False
                git(tree, "apply", data=patch)
                calls += 1
            if verify(tree, args.cmd, args.timeout) != expect_pass:
                return False
        return True

    if not check(base, expect_pass=False):
        raise ValueError("The base already passes")
    if not check(candidate):
        raise ValueError("The candidate failed verification")
    if not hunks:
        raise ValueError("The diff is empty")

    @cache
    def passes(subset: Subset) -> bool:
        return check(base, render(hunks, subset))

    return ddmin(tuple(range(len(hunks))), passes), calls


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--cmd", required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if min(args.runs, args.timeout) < 1:
        parser.error("Use positive values for --runs and --timeout")

    root = Path.cwd()
    base, candidate = [
        git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        .decode()
        .strip()
        for ref in (args.base, args.candidate)
    ]
    hunks = parse(
        git(
            root,
            "diff",
            "--binary",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--no-color",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "-U3",
            base,
            candidate,
        )
    )
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "tree"
        git(root, "worktree", "add", "-q", "--detach", str(tree), base)
        try:
            kept, calls = minimize(tree, base, candidate, args, hunks)
        finally:
            git(root, "worktree", "remove", "--force", str(tree))

    patch = render(hunks, kept)
    if args.out:
        path = args.out.absolute()
        path.write_bytes(patch)
    else:
        with tempfile.NamedTemporaryFile(suffix=".patch", delete=False) as out:
            out.write(patch)
            path = Path(out.name)
    print(
        json.dumps(
            {
                "total_hunks": len(hunks),
                "kept_hunks": len(kept),
                "dropped_hunks": len(hunks) - len(kept),
                "cmd_runs": calls,
                "verified_minimal": True,
                "patch_path": str(path),
            }
        )
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None

#!/usr/bin/env python3
"""Bound both stdin and the hook runtime. A session can always start."""

import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def setting(name: str, default: str) -> str:
    return os.getenv("KIOKU_HOOK_" + name) or os.getenv("SIM_HOOK_" + name) or default


def payload() -> bytes:
    # A pipe may stay open forever. A separate reader also works on Windows,
    # where select() only accepts sockets.
    reader = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read(1048577))"
    try:
        result = subprocess.run([sys.executable, "-I", "-c", reader], timeout=2,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    except (OSError, subprocess.SubprocessError):
        return b""
    return result.stdout if len(result.stdout) <= 1048576 else b""


def main() -> None:
    data = payload()
    capture = Path(setting("CAPTURE_DIR", "~/.local/state/kioku/capture")).expanduser()
    try:
        if (capture / "enabled").is_file():
            harness = re.sub(r"[^a-zA-Z0-9_-]", "_", setting("HARNESS", "unknown"))
            (capture / f"{harness}-{time.time_ns()}.json").write_bytes(data)
    except OSError:
        pass

    timeout = float(setting("TIMEOUT", "8"))
    if not math.isfinite(timeout) or timeout <= 0:
        return
    lib = Path(__file__).resolve().parents[1] / "lib"
    code = ("import sys; sys.path.insert(0, sys.argv[1]); "
            "from kioku.hook import main; sys.exit(main())")
    subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", code, str(lib)],
                   input=data, stderr=subprocess.DEVNULL, timeout=timeout)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Fail open even if the environment or the store is malformed.
        pass

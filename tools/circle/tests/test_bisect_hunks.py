import json
import os
import runpy
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "bisect-hunks.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "false")
    git(root, "config", "user.email", "test@example.org")
    git(root, "config", "user.name", "Tester")
    for state in ("old", "new"):
        (root / "data").write_text(
            "".join(f"{state}{i}\n" + f"context{i}\n" * 9 for i in range(13)), newline="\n"
        )
        git(root, "add", ".")
        git(root, "commit", "-qm", state)
    (root / "data").write_text("local edits")
    return root


def verify_command(repo: Path, cmd: str) -> str:
    script = repo.parent / "verify patch.py"
    script.write_text(
        "from pathlib import Path\n"
        "data = Path('data')\n"
        "lines = data.read_text().splitlines()\n"
        "log = Path(__file__).with_name('calls')\n"
        "with log.open('a') as stream: print(lines[0], file=stream)\n"
        + cmd,
        encoding="utf-8",
    )
    argv = [sys.executable, str(script)]
    return subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)


def run(repo: Path, cmd: str, *args: str, error: str = "") -> dict:
    command = verify_command(repo, cmd)
    before = git(repo, "worktree", "list", "--porcelain")
    result = subprocess.run(
        [
            sys.executable,
            SCRIPT,
            "--base",
            "HEAD~",
            "--candidate",
            "HEAD",
            "--cmd",
            command,
            *args,
        ],
        check=False,
        cwd=repo,
        capture_output=True,
        text=True,
    )
    assert git(repo, "worktree", "list", "--porcelain") == before
    assert (repo / "data").read_text() == "local edits"
    if error:
        assert result.returncode and error in result.stderr.lower()
        assert not result.stdout
        return {}
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("index", [0, 6, 12])
def test_single(repo: Path, index: int) -> None:
    log = repo.parent / "calls"
    out = repo.parent / "fix.patch"
    result = run(
        repo,
        f"assert 'new{index}' in lines",
        "--out",
        str(out),
    )
    assert result["total_hunks"] == 13
    assert result["kept_hunks"] == 1
    assert result["dropped_hunks"] == 12
    assert result["verified_minimal"] is True
    assert result["cmd_runs"] == len(log.read_text().splitlines()) - 2 <= 6
    assert Path(result["patch_path"]) == out
    assert f"+new{index}\n" in out.read_text()
    git(repo, "restore", "--source=HEAD~", "data")
    git(repo, "apply", "--check", str(out))


def test_pair(repo: Path) -> None:
    result = run(repo, "assert {'new2', 'new10'} <= set(lines)")
    patch = Path(result["patch_path"])
    try:
        assert result["kept_hunks"] == 2 and result["verified_minimal"]
        assert patch.read_text().count("diff --git") == 1
        git(repo, "restore", "--source=HEAD~", "data")
        git(repo, "apply", str(patch))
        assert (repo / "data").read_text().count("new") == 2
    finally:
        patch.unlink()


@pytest.mark.parametrize(("cmd", "error"), [("pass", "base"), ("raise SystemExit(1)", "candidate")])
def test_abort(repo: Path, cmd: str, error: str) -> None:
    run(repo, cmd, "--out", "unused", error=error)
    assert not (repo / "unused").exists()


@pytest.mark.parametrize("passing_run", [1, 2])
def test_flaky_base(repo: Path, passing_run: int) -> None:
    log = repo.parent / "calls"
    cmd = f"data.write_text('dirty')\nassert len(log.read_text().splitlines()) == {passing_run}"
    run(repo, cmd, "--runs", "2", error="the base already passes")
    assert log.read_text().splitlines() == ["old0"] * passing_run


def test_flaky(repo: Path) -> None:
    run(
        repo,
        "assert 'new0' in lines\nlog.with_name('flag').touch(exist_ok=False)",
        "--runs",
        "2",
        error="candidate",
    )


def test_bad_subset(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    main = runpy.run_path(str(SCRIPT))["main"]
    real_git = main.__globals__["git"]
    rejected = False

    def reject_once(tree: Path, *args: str, data: bytes | None = None) -> bytes:
        nonlocal rejected
        if args == ("apply", "--check") and not rejected:
            rejected = True
            raise subprocess.CalledProcessError(1, args)
        return real_git(tree, *args, data=data)

    monkeypatch.setitem(main.__globals__, "git", reject_once)
    monkeypatch.chdir(repo)
    out = repo.parent / "fix"
    monkeypatch.setattr(sys, "argv", [
        str(SCRIPT), "--base", "HEAD~", "--candidate", "HEAD",
        "--cmd", verify_command(repo, "assert 'new12' in lines"),
        "--out", str(out),
    ])
    main()
    assert rejected and out.read_text().count("@@ -") == 1


def test_timeout(repo: Path) -> None:
    run(repo, "import time\ntime.sleep(10)", "--timeout", "1", error="timed out")


def test_multiple_files(repo: Path) -> None:
    (repo / "extra file").write_text("required")
    git(repo, "add", "extra file")
    git(repo, "commit", "--amend", "--no-edit", "-q")
    out = repo.parent / "fix.patch"
    result = run(repo, "assert Path('extra file').exists() and 'new3' in lines", "--out", str(out))
    assert result["kept_hunks"] == 2
    assert out.read_text().count("diff --git") == 2
    git(repo, "restore", "--source=HEAD~", ".")
    git(repo, "apply", str(out))
    assert (repo / "extra file").read_text() == "required"


def test_windows_timeout_kills_process_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    verify = runpy.run_path(str(SCRIPT))["verify"]
    api = MagicMock(CREATE_NEW_PROCESS_GROUP=512, TimeoutExpired=subprocess.TimeoutExpired)
    proc = api.Popen.return_value.__enter__.return_value
    proc.pid = 42
    proc.wait.side_effect = subprocess.TimeoutExpired("verify", 1)
    monkeypatch.setitem(verify.__globals__, "os", SimpleNamespace(name="nt"))
    monkeypatch.setitem(verify.__globals__, "subprocess", api)
    with pytest.raises(ValueError, match="timed out"):
        verify(Path.cwd(), "verify", 1)
    assert api.Popen.call_args.kwargs["creationflags"] == 512
    assert api.run.call_args.args[0] == ["taskkill", "/F", "/T", "/PID", "42"]

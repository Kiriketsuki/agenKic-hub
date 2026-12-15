import json
import os
import shlex
import shutil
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
    git(root, "config", "user.email", "test@example.org")
    git(root, "config", "user.name", "Tester")
    for state in ("old", "new"):
        (root / "data").write_text(
            "".join(f"{state}{i}\n" + f"context{i}\n" * 9 for i in range(13))
        )
        git(root, "add", ".")
        git(root, "commit", "-qm", state)
    (root / "data").write_text("local edits")
    return root


def run(repo: Path, cmd: str, *args: str, error: str = "") -> dict:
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
            cmd,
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
        f"echo run >> {shlex.quote(str(log))}; grep -x new{index} data",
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
    result = run(repo, "grep -x new2 data && grep -x new10 data")
    patch = Path(result["patch_path"])
    try:
        assert result["kept_hunks"] == 2 and result["verified_minimal"]
        assert patch.read_text().count("diff --git") == 1
        git(repo, "restore", "--source=HEAD~", "data")
        git(repo, "apply", str(patch))
        assert (repo / "data").read_text().count("new") == 2
    finally:
        patch.unlink()


@pytest.mark.parametrize(("cmd", "error"), [("true", "base"), ("false", "candidate")])
def test_abort(repo: Path, cmd: str, error: str) -> None:
    run(repo, cmd, "--out", "unused", error=error)
    assert not (repo / "unused").exists()


@pytest.mark.parametrize("passing_run", [1, 2])
def test_flaky_base(repo: Path, passing_run: int) -> None:
    log = repo.parent / "calls"
    path = shlex.quote(str(log))
    cmd = (
        f"head -n 1 data >> {path}; echo dirty > data; "
        f'test "$(wc -l < {path})" -eq {passing_run}'
    )
    run(repo, cmd, "--runs", "2", error="the base already passes")
    assert log.read_text().splitlines() == ["old0"] * passing_run


def test_flaky(repo: Path) -> None:
    flag = shlex.quote(str(repo.parent / "flag"))
    run(
        repo,
        f"grep -x new0 data && test ! -e {flag} && touch {flag}",
        "--runs",
        "2",
        error="candidate",
    )


def test_bad_subset(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wrapper = repo.parent / "git"
    wrapper.write_text(
        '#!/bin/sh\nif [ "$1 $2" = "apply --check" ] && [ ! -e "$MARK" ]; then\n'
        '  touch "$MARK"\n  exit 1\nfi\nexec "$REAL_GIT" "$@"\n'
    )
    wrapper.chmod(0o755)
    mark = repo.parent / "rejected"
    monkeypatch.setenv("REAL_GIT", str(shutil.which("git")))
    monkeypatch.setenv("MARK", str(mark))
    monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
    result = run(repo, "grep -x new12 data", "--out", str(repo.parent / "fix"))
    assert mark.exists() and result["kept_hunks"] == 1


def test_timeout(repo: Path) -> None:
    run(repo, "sleep 10", "--timeout", "1", error="timed out")


def test_multiple_files(repo: Path) -> None:
    (repo / "extra file").write_text("required")
    git(repo, "add", "extra file")
    git(repo, "commit", "--amend", "--no-edit", "-q")
    out = repo.parent / "fix.patch"
    result = run(repo, "test -f 'extra file' && grep -x new3 data", "--out", str(out))
    assert result["kept_hunks"] == 2
    assert out.read_text().count("diff --git") == 2
    git(repo, "restore", "--source=HEAD~", ".")
    git(repo, "apply", str(out))
    assert (repo / "extra file").read_text() == "required"

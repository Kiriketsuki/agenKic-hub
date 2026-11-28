import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HOOKS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "codex_adapter", HOOKS / "codex-hook-adapter.py"
)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class HookAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.target = self.root / "target.sh"

    def run_hook(
        self, wrapper: str, body: str, payload: dict, event: str | None = None
    ) -> subprocess.CompletedProcess:
        self.target.write_text("#!/bin/bash\n" + body + "\n")
        command = ["bash", str(HOOKS / wrapper)]
        if event:
            command.append(event)
        command.append(str(self.target))
        return subprocess.run(
            command,
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=self.root,
            timeout=5,
        )

    def test_guard_deny_becomes_one_valid_response(self) -> None:
        result = self.run_hook(
            "normalize-command-hook.sh",
            "echo blocked >&2; exit 2",
            {"tool_input": {"cmd": "git push"}},
        )
        self.assertEqual(result.returncode, 0)
        response = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(response["permissionDecision"], "deny")
        self.assertIn("blocked", response["permissionDecisionReason"])

    def test_json_stream_never_reaches_codex_stdout(self) -> None:
        result = self.run_hook(
            "normalize-command-hook.sh",
            "printf '{}\\n{}\\n'",
            {"tool_input": {"cmd": "true"}},
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("{}", result.stderr)

    def test_command_preserves_workdir_and_envelope(self) -> None:
        repo = self.root / "repo"
        repo.mkdir()
        received = self.root / "received.json"
        result = self.run_hook(
            "normalize-command-hook.sh",
            f"cat > '{received}'; pwd >&2",
            {
                "session_id": "fixture",
                "cwd": str(self.root),
                "tool_input": {"cmd": "git status", "workdir": str(repo)},
            },
        )
        self.assertEqual(result.returncode, 0)
        payload = json.loads(received.read_text())
        self.assertEqual(payload["session_id"], "fixture")
        self.assertEqual(payload["tool_input"]["command"], "git status")
        self.assertEqual(payload["tool_input"]["workdir"], str(repo))
        self.assertEqual(result.stderr.strip(), str(repo))

    def test_relative_edit_uses_payload_cwd(self) -> None:
        repo = self.root / "repo"
        repo.mkdir()
        received = self.root / "received.json"
        result = self.run_hook(
            "normalize-edit-hook.sh",
            f"cat > '{received}'",
            {"cwd": str(repo), "tool_input": {"file_path": "x.py"}},
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            json.loads(received.read_text())["tool_input"]["file_path"],
            str(repo / "x.py"),
        )

    def test_patch_forms_and_move_paths(self) -> None:
        patch = (
            "*** Begin Patch\n*** Update File: a.py\n*** Move to: b.py\n"
            "*** Delete File: c.py\n*** Add File: d.py\n*** End Patch"
        )
        inputs = [{"patch": patch}, patch, {"command": patch}]
        for native_input in inputs:
            with self.subTest(native_input=type(native_input).__name__):
                received = self.root / "paths.jsonl"
                received.unlink(missing_ok=True)
                result = self.run_hook(
                    "normalize-edit-hook.sh",
                    f"jq -c . >> '{received}'",
                    {"cwd": str(self.root), "tool_input": native_input},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                paths = [
                    json.loads(line)["tool_input"]["file_path"]
                    for line in received.read_text().splitlines()
                ]
                self.assertEqual(
                    paths,
                    [
                        str(self.root / name)
                        for name in ("a.py", "b.py", "c.py", "d.py")
                    ],
                )

    def test_multi_file_context_is_one_response(self) -> None:
        body = (
            'jq \'{hookSpecificOutput:{hookEventName:"PostToolUse",'
            "additionalContext:.tool_input.file_path}}'"
        )
        result = self.run_hook(
            "normalize-edit-hook.sh",
            body,
            {"tool_input": {"patch": "*** Update File: a.py\n*** Update File: b.py"}},
        )
        self.assertEqual(result.returncode, 0)
        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("a.py", context)
        self.assertIn("b.py", context)

    def test_later_clean_file_does_not_hide_failure(self) -> None:
        body = (
            "file=$(jq -r .tool_input.file_path); "
            "if [[ $file == */a.py ]]; then echo broken >&2; exit 2; fi"
        )
        result = self.run_hook(
            "normalize-edit-hook.sh",
            body,
            {"tool_input": {"patch": "*** Update File: a.py\n*** Update File: b.py"}},
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("broken", result.stderr)

    def test_session_start_plain_text_becomes_context(self) -> None:
        result = self.run_hook(
            "normalize-lifecycle-hook.sh",
            "echo 'preflight ready'",
            {"cwd": str(self.root)},
            "SessionStart",
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"],
            "preflight ready",
        )

    def test_stop_plain_text_goes_to_stderr(self) -> None:
        result = self.run_hook(
            "normalize-lifecycle-hook.sh",
            "echo 'sync complete'",
            {"cwd": str(self.root)},
            "Stop",
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("sync complete", result.stderr)

    def test_optional_null_output_never_crashes(self) -> None:
        for wrapper, payload in [
            ("normalize-command-hook.sh", {"tool_input": {"cmd": "true"}}),
            (
                "normalize-edit-hook.sh",
                {
                    "tool_input": {
                        "patch": "*** Update File: a.py\n*** Update File: b.py"
                    }
                },
            ),
        ]:
            with self.subTest(wrapper=wrapper):
                result = self.run_hook(
                    wrapper, "echo '{\"hookSpecificOutput\":null}'", payload
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), {})

    def test_wrong_output_shape_is_a_diagnostic(self) -> None:
        result = self.run_hook(
            "normalize-command-hook.sh",
            "echo '{\"hookSpecificOutput\":[]}'",
            {"tool_input": {"cmd": "true"}},
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("hookSpecificOutput", result.stderr)

    def test_lifecycle_failure_preserves_reason_on_stderr(self) -> None:
        result = self.run_hook(
            "normalize-lifecycle-hook.sh",
            'echo \'{"decision":"block","reason":"fixture deny"}\'; exit 2',
            {"cwd": str(self.root)},
            "Stop",
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("fixture deny", result.stderr)

    def test_ask_decision_survives(self) -> None:
        result = self.run_hook(
            "normalize-command-hook.sh",
            'echo \'{"hookSpecificOutput":{"hookEventName":"PreToolUse",'
            '"permissionDecision":"ask"}}\'',
            {"tool_input": {"cmd": "git push"}},
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "ask"
        )

    def test_allow_includes_the_original_native_input(self) -> None:
        values = {"cmd": "git status", "yield_time_ms": 1000}
        result = self.run_hook(
            "normalize-command-hook.sh",
            'echo \'{"hookSpecificOutput":{"hookEventName":"PreToolUse",'
            '"permissionDecision":"allow"}}\'',
            {"tool_input": values},
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"], values
        )

    def test_missing_target_is_an_explicit_error(self) -> None:
        result = subprocess.run(
            [
                "bash",
                str(HOOKS / "normalize-command-hook.sh"),
                str(self.root / "missing.sh"),
            ],
            input=json.dumps({"tool_input": {"cmd": "true"}}),
            text=True,
            capture_output=True,
            timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing.sh", result.stderr)

    def test_real_python_checker_receives_native_patch_paths(self) -> None:
        # The hub keeps the checker in harnesses/claude-code/hooks. The vault keeps
        # it in Agents/Claude/hooks. Use whichever layout this copy sits in.
        candidates = [
            HOOKS.parents[1] / "claude-code/hooks/python-syntax-check.sh",
            HOOKS.parents[1] / "Claude/hooks/python-syntax-check.sh",
        ]
        checker = next((c for c in candidates if c.is_file()), None)
        if checker is None:
            self.skipTest("python-syntax-check.sh is not in a known layout")
        (self.root / "bad.py").write_text("def broken(:\n")
        (self.root / "good.py").write_text("value = 1\n")
        result = subprocess.run(
            ["bash", str(HOOKS / "normalize-edit-hook.sh"), str(checker)],
            input=json.dumps(
                {
                    "cwd": str(self.root),
                    "tool_input": {
                        "patch": "*** Update File: bad.py\n*** Update File: good.py"
                    },
                }
            ),
            text=True,
            capture_output=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn(str(self.root / "bad.py"), result.stderr)
        self.assertIn("invalid syntax", result.stderr)
        self.assertFalse((self.root / "__pycache__").exists())

    def test_windows_selects_git_bash_instead_of_wsl(self) -> None:
        git = self.root / "Program Files/Git/cmd/git.exe"
        bash = self.root / "Program Files/Git/bin/bash.exe"
        git.parent.mkdir(parents=True)
        bash.parent.mkdir(parents=True)
        git.touch()
        bash.touch()
        with patch.dict(adapter.os.environ, {"CODEX_GIT_BASH": ""}):
            with patch.object(adapter.shutil, "which", return_value=str(git)):
                self.assertEqual(adapter.bash_executable(windows=True), bash)

    def test_missing_explicit_git_bash_is_an_error(self) -> None:
        with patch.dict(
            adapter.os.environ, {"CODEX_GIT_BASH": str(self.root / "missing.exe")}
        ):
            with self.assertRaisesRegex(FileNotFoundError, "CODEX_GIT_BASH"):
                adapter.bash_executable(windows=True)


if __name__ == "__main__":
    unittest.main()

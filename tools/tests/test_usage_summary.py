"""Tests for tools/usage-summary.py."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "tools" / "usage-summary.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("usage_summary", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["usage_summary"] = module
    spec.loader.exec_module(module)
    return module


usage_summary = _load_module()


def _write_jsonl(path: Path, lines: list[str | dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = [
        item if isinstance(item, str) else json.dumps(item) for item in lines
    ]
    path.write_text("\n".join(rendered) + "\n", encoding="utf-8")


def test_claude_and_openai_codex_aggregation(tmp_path: Path) -> None:
    claude_log = tmp_path / "claude" / "session.jsonl"
    _write_jsonl(
        claude_log,
        [
            {"type": "user", "message": {"role": "user", "content": "hello"}},
            {
                "type": "assistant",
                "message": {
                    "model": "claude-sonnet-4-6",
                    "usage": {
                        "input_tokens": 100,
                        "cache_creation_input_tokens": 200,
                        "cache_read_input_tokens": 700,
                        "output_tokens": 50,
                    },
                },
            },
            {
                "type": "assistant",
                "message": {
                    "model": "claude-opus-4-6",
                    "usage": {
                        "input_tokens": 50,
                        "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": 950,
                        "output_tokens": 80,
                        "thinking_tokens": 20,
                    },
                },
            },
        ],
    )

    codex_log = tmp_path / "codex" / "rollout.jsonl"
    _write_jsonl(
        codex_log,
        [
            {"type": "turn_context", "payload": {"model": "gpt-5.4"}},
            {
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {
                        "last_token_usage": {
                            "input_tokens": 1000,
                            "cached_input_tokens": 750,
                            "output_tokens": 120,
                            "reasoning_output_tokens": 30,
                        },
                        "total_token_usage": {
                            "input_tokens": 99999,
                        },
                    },
                },
            },
            {
                "model": "gpt-5.4",
                "usage": {
                    "input_tokens": 400,
                    "input_tokens_details": {"cached_tokens": 100},
                    "output_tokens": 60,
                    "output_tokens_details": {"reasoning_tokens": 10},
                },
            },
            {
                "model": "gpt-4o",
                "usage": {
                    "prompt_tokens": 200,
                    "prompt_tokens_details": {"cached_tokens": 50},
                    "completion_tokens": 40,
                    "completion_tokens_details": {"reasoning_tokens": 5},
                },
            },
        ],
    )

    data = usage_summary.summarize_paths([tmp_path]).to_dict()

    assert data["files_scanned"] == 2
    assert data["symlinks_skipped"] == 0
    assert data["malformed_lines"] == 0
    assert data["calls"] == 5
    # uncached_input: 100 + 50 + (1000-750) + (400-100) + (200-50) = 850
    assert data["uncached_input"] == 850
    assert data["cache_write"] == 200
    # cache_read: 700 + 950 + 750 + 100 + 50 = 2550
    assert data["cache_read"] == 2550
    # output: 50 + 80 + 120 + 60 + 40 = 350
    assert data["output"] == 350
    # reasoning: 0 + 20 + 30 + 10 + 5 = 65
    assert data["reasoning"] == 65
    # cache_hit_rate: 2550 / (850 + 200 + 2550) = 2550 / 3600
    assert data["cache_hit_rate"] == pytest.approx(2550 / 3600)

    assert data["models"]["claude-sonnet-4-6"]["calls"] == 1
    assert data["models"]["claude-opus-4-6"]["calls"] == 1
    assert data["models"]["gpt-5.4"]["calls"] == 2
    assert data["models"]["gpt-5.4"]["uncached_input"] == 550
    assert data["models"]["gpt-5.4"]["cache_read"] == 850
    assert data["models"]["gpt-5.4"]["reasoning"] == 40
    assert data["models"]["gpt-4o"]["calls"] == 1
    assert data["models"]["gpt-4o"]["uncached_input"] == 150


def test_symlink_files_and_dirs_skipped(tmp_path: Path) -> None:
    outside_dir = tmp_path / "outside"
    outside_log = outside_dir / "secret.jsonl"
    _write_jsonl(
        outside_log,
        [
            {
                "model": "claude-opus-4-6",
                "message": {
                    "model": "claude-opus-4-6",
                    "usage": {
                        "input_tokens": 9999,
                        "cache_read_input_tokens": 9999,
                        "output_tokens": 9999,
                    },
                },
            }
        ],
    )

    scan_dir = tmp_path / "scan"
    regular_log = scan_dir / "regular.jsonl"
    _write_jsonl(
        regular_log,
        [
            {
                "model": "gpt-5.4",
                "usage": {
                    "input_tokens": 100,
                    "input_tokens_details": {"cached_tokens": 50},
                    "output_tokens": 20,
                },
            }
        ],
    )

    file_link = scan_dir / "linked.jsonl"
    dir_link = scan_dir / "linked_dir"
    broken_link = scan_dir / "broken.jsonl"
    try:
        os.symlink(outside_log, file_link)
        os.symlink(outside_dir, dir_link)
        os.symlink(tmp_path / "does-not-exist.jsonl", broken_link)
    except OSError as exc:
        pytest.skip(f"Symlinks unavailable in test environment: {exc}")

    # Direct symlink path on CLI and directory containing symlinks
    data = usage_summary.summarize_paths([file_link, scan_dir]).to_dict()

    assert data["files_scanned"] == 1
    assert data["symlinks_skipped"] == 4
    assert data["calls"] == 1
    assert data["uncached_input"] == 50
    assert data["cache_read"] == 50
    assert data["output"] == 20
    assert "claude-opus-4-6" not in data["models"]


def test_zero_denominator_cache_hit_rate(tmp_path: Path) -> None:
    empty_log = tmp_path / "empty.jsonl"
    empty_log.write_text("", encoding="utf-8")

    zero_log = tmp_path / "zero.jsonl"
    _write_jsonl(
        zero_log,
        [
            {"type": "user", "message": {"role": "user", "content": "hi"}},
            {
                "model": "gpt-5.4",
                "usage": {
                    "input_tokens": 0,
                    "output_tokens": 12,
                },
            },
        ],
    )

    empty_summary = usage_summary.summarize_paths([empty_log]).to_dict()
    assert empty_summary["calls"] == 0
    assert empty_summary["cache_hit_rate"] == 0.0

    zero_summary = usage_summary.summarize_paths([zero_log]).to_dict()
    assert zero_summary["calls"] == 1
    assert zero_summary["output"] == 12
    assert zero_summary["cache_hit_rate"] == 0.0
    assert zero_summary["models"]["gpt-5.4"]["cache_hit_rate"] == 0.0


def test_no_raw_prompt_leakage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret_a = "CANARY_USER_PROMPT_9f3a2b"
    secret_b = "CANARY_ASSISTANT_REPLY_7c1d8e"
    secret_c = "CANARY_MALFORMED_LINE_4a6b9c"
    log_file = tmp_path / "prompts.jsonl"
    _write_jsonl(
        log_file,
        [
            {"type": "user", "prompt": secret_a, "message": {"content": secret_a}},
            {
                "type": "assistant",
                "message": {
                    "model": "claude-sonnet-4-6",
                    "content": [{"type": "text", "text": secret_b}],
                    "usage": {
                        "input_tokens": 40,
                        "cache_read_input_tokens": 60,
                        "output_tokens": 15,
                    },
                },
            },
            f'{{"broken": "{secret_c}"',
        ],
    )

    assert usage_summary.main([str(log_file)]) == 0
    text_out = capsys.readouterr()
    assert usage_summary.main([str(log_file), "--json"]) == 0
    json_out = capsys.readouterr()

    for stream in (text_out.out, text_out.err, json_out.out, json_out.err):
        for secret in (secret_a, secret_b, secret_c):
            assert secret not in stream


def test_malformed_lines_and_invalid_values(tmp_path: Path) -> None:
    log_file = tmp_path / "mixed.jsonl"
    _write_jsonl(
        log_file,
        [
            "",
            "   ",
            "{not valid json",
            "[1, 2, 3]",
            '"just a string"',
            {"type": "event_msg", "payload": {"type": "token_count", "info": None}},
            {
                "usage": {
                    "input_tokens": -10,
                    "cached_input_tokens": True,
                    "output_tokens": "bad",
                    "reasoning_tokens": 7,
                }
            },
            {
                "model": "gpt-5.4",
                "usage": {
                    "input_tokens": 50,
                    "input_tokens_details": {"cached_tokens": 90},
                    "output_tokens": 10,
                },
            },
        ],
    )

    data = usage_summary.summarize_paths([log_file]).to_dict()
    assert data["files_scanned"] == 1
    assert data["malformed_lines"] == 3
    assert data["calls"] == 2
    # cached_tokens > input_tokens clamps uncached_input to 0
    assert data["uncached_input"] == 0
    assert data["cache_read"] == 90
    assert data["output"] == 10
    assert data["reasoning"] == 7
    assert data["models"]["unknown"]["calls"] == 1
    assert data["models"]["gpt-5.4"]["calls"] == 1


def test_python_isolated_mode_cli(tmp_path: Path) -> None:
    log_file = tmp_path / "isolated.jsonl"
    _write_jsonl(
        log_file,
        [
            {
                "type": "assistant",
                "message": {
                    "model": "claude-sonnet-4-6",
                    "usage": {
                        "input_tokens": 30,
                        "cache_creation_input_tokens": 20,
                        "cache_read_input_tokens": 50,
                        "output_tokens": 10,
                    },
                },
            }
        ],
    )
    non_jsonl = tmp_path / "notes.txt"
    non_jsonl.write_text('{"usage":{"input_tokens":999}}\n', encoding="utf-8")

    json_proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPT_PATH), str(tmp_path), "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(json_proc.stdout)
    assert payload["files_scanned"] == 1
    assert payload["calls"] == 1
    assert payload["uncached_input"] == 30
    assert payload["cache_write"] == 20
    assert payload["cache_read"] == 50
    assert payload["output"] == 10
    assert payload["reasoning"] == 0
    assert payload["cache_hit_rate"] == pytest.approx(0.5)
    assert payload["models"]["claude-sonnet-4-6"]["calls"] == 1

    text_proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPT_PATH), str(tmp_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Usage Summary" in text_proc.stdout
    assert "uncached_input: 30" in text_proc.stdout
    assert "cache_hit_rate: 0.5000" in text_proc.stdout
    assert "claude-sonnet-4-6: calls=1" in text_proc.stdout

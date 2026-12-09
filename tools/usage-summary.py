#!/usr/bin/env python3
"""Summarize token usage from JSONL agent logs without printing raw lines.

Supports Claude `message.usage` and OpenAI/Codex `usage` shapes. Skips
symlinks and reports aggregate and per-model token counts.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ModelStats:
    """Aggregated token and call counters for one model or the whole run."""

    calls: int = 0
    uncached_input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0
    reasoning: int = 0

    @property
    def cache_hit_rate(self) -> float:
        """Return cache read share of total input tokens, or 0.0 when zero."""
        denom = self.uncached_input + self.cache_write + self.cache_read
        if denom <= 0:
            return 0.0
        return self.cache_read / denom

    def add(
        self,
        uncached_input: int,
        cache_write: int,
        cache_read: int,
        output: int,
        reasoning: int,
    ) -> None:
        self.calls += 1
        self.uncached_input += uncached_input
        self.cache_write += cache_write
        self.cache_read += cache_read
        self.output += output
        self.reasoning += reasoning

    def to_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "uncached_input": self.uncached_input,
            "cache_write": self.cache_write,
            "cache_read": self.cache_read,
            "output": self.output,
            "reasoning": self.reasoning,
            "cache_hit_rate": self.cache_hit_rate,
        }


@dataclass
class UsageSummary:
    """Aggregate usage counters across scanned JSONL files."""

    files_scanned: int = 0
    symlinks_skipped: int = 0
    malformed_lines: int = 0
    totals: ModelStats = field(default_factory=ModelStats)
    models: dict[str, ModelStats] = field(default_factory=dict)

    def record_call(
        self,
        model: str,
        uncached_input: int,
        cache_write: int,
        cache_read: int,
        output: int,
        reasoning: int,
    ) -> None:
        self.totals.add(uncached_input, cache_write, cache_read, output, reasoning)
        bucket = self.models.setdefault(model, ModelStats())
        bucket.add(uncached_input, cache_write, cache_read, output, reasoning)

    def to_dict(self) -> dict[str, Any]:
        return {
            "files_scanned": self.files_scanned,
            "symlinks_skipped": self.symlinks_skipped,
            "malformed_lines": self.malformed_lines,
            "calls": self.totals.calls,
            "uncached_input": self.totals.uncached_input,
            "cache_write": self.totals.cache_write,
            "cache_read": self.totals.cache_read,
            "output": self.totals.output,
            "reasoning": self.totals.reasoning,
            "cache_hit_rate": self.totals.cache_hit_rate,
            "models": {
                name: self.models[name].to_dict()
                for name in sorted(self.models)
            },
        }


def _as_nonneg_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if not math.isfinite(value) or value < 0:
        return 0
    return int(value)


def _first_int(mapping: dict[str, Any] | None, *keys: str) -> int:
    if not isinstance(mapping, dict):
        return 0
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return _as_nonneg_int(mapping[key])
    return 0


def _normalize_model(value: Any) -> str:
    if not isinstance(value, str):
        return "unknown"
    cleaned = " ".join(value.split())
    return cleaned or "unknown"


def _parse_anthropic_usage(
    usage: dict[str, Any], model: str
) -> tuple[str, int, int, int, int, int]:
    uncached_input = _first_int(usage, "input_tokens")
    cache_write = _first_int(usage, "cache_creation_input_tokens")
    if (
        "cache_creation_input_tokens" not in usage
        and isinstance(usage.get("cache_creation"), dict)
    ):
        cache_write = sum(_as_nonneg_int(v) for v in usage["cache_creation"].values())
    cache_read = _first_int(usage, "cache_read_input_tokens")
    output = _first_int(usage, "output_tokens")
    reasoning = _first_int(usage, "reasoning_tokens", "thinking_tokens")
    return model, uncached_input, cache_write, cache_read, output, reasoning


def _parse_openai_usage(
    usage: dict[str, Any], model: str
) -> tuple[str, int, int, int, int, int]:
    total_input = _first_int(usage, "input_tokens", "prompt_tokens")
    input_details = usage.get("input_tokens_details")
    if not isinstance(input_details, dict):
        input_details = usage.get("prompt_tokens_details")
    cache_read = _first_int(usage, "cached_input_tokens", "cached_tokens")
    if cache_read == 0 and isinstance(input_details, dict):
        cache_read = _first_int(input_details, "cached_tokens", "cached_input_tokens")
    cache_write = _first_int(usage, "cache_write_tokens")
    uncached_input = max(0, total_input - cache_read)

    output = _first_int(usage, "output_tokens", "completion_tokens")
    output_details = usage.get("output_tokens_details")
    if not isinstance(output_details, dict):
        output_details = usage.get("completion_tokens_details")
    reasoning = _first_int(usage, "reasoning_output_tokens", "reasoning_tokens")
    if reasoning == 0 and isinstance(output_details, dict):
        reasoning = _first_int(
            output_details, "reasoning_tokens", "reasoning_output_tokens"
        )
    return model, uncached_input, cache_write, cache_read, output, reasoning


def _parse_usage_dict(
    usage: dict[str, Any], model: str
) -> tuple[str, int, int, int, int, int]:
    if (
        "cache_creation_input_tokens" in usage
        or "cache_read_input_tokens" in usage
        or isinstance(usage.get("cache_creation"), dict)
    ):
        return _parse_anthropic_usage(usage, model)
    return _parse_openai_usage(usage, model)


def _context_model(record: dict[str, Any]) -> str | None:
    rtype = record.get("type")
    if rtype in ("turn_context", "session_meta") and isinstance(
        record.get("payload"), dict
    ):
        raw = record["payload"].get("model")
        if isinstance(raw, str) and raw.strip():
            return " ".join(raw.split())
    return None


def _extract_usage_entry(
    record: dict[str, Any], session_model: str | None
) -> tuple[str, int, int, int, int, int] | None:
    message = record.get("message")
    if isinstance(message, dict) and isinstance(message.get("usage"), dict):
        model = _normalize_model(
            message.get("model") or record.get("model") or session_model
        )
        return _parse_anthropic_usage(message["usage"], model)

    if record.get("type") == "event_msg" and isinstance(record.get("payload"), dict):
        payload = record["payload"]
        if payload.get("type") == "token_count" and isinstance(
            payload.get("info"), dict
        ):
            last_usage = payload["info"].get("last_token_usage")
            if isinstance(last_usage, dict):
                model = _normalize_model(
                    payload.get("model") or record.get("model") or session_model
                )
                return _parse_usage_dict(last_usage, model)
        return None

    usage = None
    raw_model = record.get("model")
    if isinstance(record.get("usage"), dict):
        usage = record["usage"]
    elif isinstance(record.get("response"), dict) and isinstance(
        record["response"].get("usage"), dict
    ):
        usage = record["response"]["usage"]
        raw_model = record["response"].get("model") or raw_model
    elif isinstance(record.get("payload"), dict) and isinstance(
        record["payload"].get("usage"), dict
    ):
        usage = record["payload"]["usage"]
        raw_model = record["payload"].get("model") or raw_model

    if usage is None:
        return None
    model = _normalize_model(raw_model or session_model)
    return _parse_usage_dict(usage, model)


def _iter_jsonl_files(paths: list[Path], summary: UsageSummary) -> list[Path]:
    discovered: list[Path] = []
    for raw_path in paths:
        if raw_path.is_symlink():
            summary.symlinks_skipped += 1
            continue
        if not raw_path.exists():
            continue
        if raw_path.is_file():
            discovered.append(raw_path)
            continue
        if raw_path.is_dir():
            for dirpath, dirnames, filenames in os.walk(raw_path, followlinks=False):
                kept_dirs: list[str] = []
                for dname in sorted(dirnames):
                    dpath = Path(dirpath) / dname
                    if dpath.is_symlink():
                        summary.symlinks_skipped += 1
                    else:
                        kept_dirs.append(dname)
                dirnames[:] = kept_dirs
                for fname in sorted(filenames):
                    fpath = Path(dirpath) / fname
                    if fpath.is_symlink():
                        summary.symlinks_skipped += 1
                        continue
                    if fname.endswith(".jsonl") and fpath.is_file():
                        discovered.append(fpath)
    return discovered


def _open_regular_text(path: Path):
    if path.is_symlink():
        return None
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return None
    try:
        return os.fdopen(fd, "r", encoding="utf-8", errors="replace")
    except OSError:
        os.close(fd)
        return None


def _process_file(path: Path, summary: UsageSummary) -> None:
    handle = _open_regular_text(path)
    if handle is None:
        if path.is_symlink():
            summary.symlinks_skipped += 1
        return
    summary.files_scanned += 1
    session_model: str | None = None
    with handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                summary.malformed_lines += 1
                continue
            if not isinstance(record, dict):
                summary.malformed_lines += 1
                continue
            ctx_model = _context_model(record)
            if ctx_model is not None:
                session_model = ctx_model
            parsed = _extract_usage_entry(record, session_model)
            if parsed is not None:
                summary.record_call(*parsed)


def summarize_paths(paths: list[Path]) -> UsageSummary:
    """Walk paths (skipping symlinks) and aggregate usage metrics."""
    summary = UsageSummary()
    for path in _iter_jsonl_files(paths, summary):
        _process_file(path, summary)
    return summary


def format_text(summary: UsageSummary) -> str:
    """Format aggregated usage metrics as plain text without raw log lines."""
    data = summary.to_dict()
    lines = [
        "Usage Summary",
        f"  files_scanned: {data['files_scanned']}",
        f"  symlinks_skipped: {data['symlinks_skipped']}",
        f"  malformed_lines: {data['malformed_lines']}",
        f"  calls: {data['calls']}",
        f"  uncached_input: {data['uncached_input']}",
        f"  cache_write: {data['cache_write']}",
        f"  cache_read: {data['cache_read']}",
        f"  output: {data['output']}",
        f"  reasoning: {data['reasoning']}",
        f"  cache_hit_rate: {data['cache_hit_rate']:.4f}",
    ]
    models = data["models"]
    if models:
        lines.append("  models:")
        for name, stats in models.items():
            lines.append(
                f"    {name}: calls={stats['calls']} "
                f"uncached_input={stats['uncached_input']} "
                f"cache_write={stats['cache_write']} "
                f"cache_read={stats['cache_read']} "
                f"output={stats['output']} "
                f"reasoning={stats['reasoning']} "
                f"cache_hit_rate={stats['cache_hit_rate']:.4f}"
            )
    else:
        lines.append("  models: none")
    return "\n".join(lines)


def _default_paths() -> list[Path]:
    home = Path.home()
    candidates = [
        home / ".claude" / "projects",
        home / ".codex" / "sessions",
    ]
    return [p for p in candidates if not p.is_symlink() and p.exists()]


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for summarizing JSONL token usage logs."""
    parser = argparse.ArgumentParser(
        description="Aggregate token usage metrics from JSONL logs."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="JSONL files or directories to scan.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Shortcut for --format json.",
    )
    args = parser.parse_args(argv)
    fmt = "json" if args.json else args.format
    targets = [Path(p) for p in args.paths] if args.paths else _default_paths()
    summary = summarize_paths(targets)
    if fmt == "json":
        print(json.dumps(summary.to_dict(), indent=2))
    else:
        print(format_text(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())

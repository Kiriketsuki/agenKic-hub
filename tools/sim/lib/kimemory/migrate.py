"""Migrate Claude Code auto-memory files into KIMemory events.

user, project and reference files become facts. feedback files become
problems, each with one backfilled attempt. MEMORY.md index files are not
read. Each record keeps its source path, the sha256 of the raw file bytes and
the raw frontmatter block, so frontmatter + body rebuilds the exact bytes.

The idempotency key is sha256(account | path relative to the config dir |
content sha256). A second run skips every key that the store already holds.
"""

import hashlib
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import scope, store

FM_RE = re.compile(r"\A---\r?\n(.*?)(?:\r?\n)---(?:\r?\n|\Z)", re.S)
FIELD_RE = re.compile(r"^\s*(name|description|type|modified):\s*(.*?)\s*$", re.M)
FACT_TYPES = ("user", "project", "reference")
BATCH = 200


def _account_dirs(home: Path) -> tuple[tuple[str, Path], ...]:
    """Return (account, config_dir) pairs from accounts.json, defaulting to personal/.claude."""
    dirs: list[tuple[str, Path]] = []
    seen_personal = False
    for account, rule in scope._account_map().items():
        if not scope.valid_account(account) or not isinstance(rule, dict):
            continue
        for entry in rule.get("config_dirs", []):
            if not isinstance(entry, str) or not entry:
                continue
            if entry.startswith("~/"):
                config = home / entry[2:]
            elif entry.startswith("/"):
                config = Path(entry)
            else:
                config = home / entry
            dirs.append((account, config))
            if account == "personal":
                seen_personal = True
    if not seen_personal:
        dirs.insert(0, ("personal", home / ".claude"))
    return tuple(dirs)


@dataclass
class Source:
    account: str
    config: Path
    path: Path

    @property
    def rel(self) -> str:
        return self.path.relative_to(self.config).as_posix()

    @property
    def slug(self) -> str:
        return self.path.relative_to(self.config / "projects").parts[0]


@dataclass
class Plan:
    sources: list = field(default_factory=list)
    parsed: list = field(default_factory=list)
    unparsed: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)
    index_files: int = 0


def discover(home: Path) -> Plan:
    plan, seen = Plan(), {}
    for account, config in _account_dirs(home):
        for memory in sorted((config / "projects").glob("*/memory")):
            for path in sorted(p for p in memory.rglob("*") if p.is_file()):
                src = Source(account, config, path)
                real = os.path.realpath(path)
                if real in seen:
                    plan.duplicates.append((src.rel, seen[real]))
                    continue
                seen[real] = f"{account}:{src.rel}"
                if path.name == "MEMORY.md":
                    plan.index_files += 1
                elif path.suffix != ".md":
                    plan.skipped.append(f"{account}:{src.rel}")
                else:
                    plan.sources.append(src)
    return plan


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'")
    return text


def parse(src: Source) -> dict:
    """Return the parsed record. Raise ValueError when the file does not parse."""
    raw = src.path.read_bytes()
    text = raw.decode("utf-8")  # strict: a bad byte must not pass silently
    match = FM_RE.match(text)
    if not match:
        raise ValueError("no frontmatter block")
    fields = {k: _unquote(v) for k, v in FIELD_RE.findall(match.group(1))}
    kind = fields.get("type", "")
    if kind not in FACT_TYPES + ("feedback",):
        raise ValueError(f"missing or unknown type {kind!r}")
    sha = hashlib.sha256(raw).hexdigest()
    key = hashlib.sha256(f"{src.account}|{src.rel}|{sha}".encode()).hexdigest()
    mtime = datetime.fromtimestamp(src.path.stat().st_mtime, timezone.utc)
    return {
        "account": src.account, "rel": src.rel, "slug": src.slug, "type": kind,
        "name": fields.get("name") or src.path.stem,
        "description": fields.get("description", ""),
        "frontmatter": text[: match.end()], "body": text[match.end():],
        "sha256": sha, "key": key,
        "round": (fields.get("modified") or mtime.isoformat())[:10],
    }


def plan_all(home: Path) -> Plan:
    plan = discover(home)
    for src in plan.sources:
        try:
            plan.parsed.append(parse(src))
        except (ValueError, UnicodeDecodeError, OSError) as error:
            plan.unparsed.append(f"{src.account}:{src.rel}: {error}")
    return plan


def existing_keys(root: Path) -> set:
    events, _ = store.read_events(root)
    return {e["source"]["key"] for e in events if isinstance(e.get("source"), dict)
            and "key" in e["source"]}


def to_events(rec: dict, repo: str, actor: str) -> list[dict]:
    common = {"actor": actor, "account": rec["account"], "repo": repo}
    source = {"path": rec["rel"], "sha256": rec["sha256"],
              "frontmatter": rec["frontmatter"], "key": rec["key"]}
    if rec["type"] in FACT_TYPES:
        return [store.make_event("fact.put", **common, id=store.new_id("F"), type=rec["type"],
                                 name=rec["name"], description=rec["description"],
                                 body=rec["body"], source=source)]
    pid = store.new_id("P")
    name = rec["description"] or rec["name"]
    return [
        store.make_event("problem.open", **common, id=pid, name=name, slug=rec["name"],
                         notes=rec["body"], domain=repo, opened_round=rec["round"],
                         source=source),
        store.make_event("attempt.add", **common, id=store.new_id("A"), problem=pid,
                         author=f"migration:{rec['account']}", round=rec["round"], sample="",
                         accepted=True, backfilled=True,
                         what=rec["body"].strip() or name, files=[rec["rel"]], predicted=[],
                         domain=repo),
    ]


def run(home: Path, root: Path) -> dict:
    plan = plan_all(home)
    have = existing_keys(root)
    repos: dict[str, str] = {}
    actor = f"sim-migrate@{store.host()}"
    batch, added, skipped = [], Counter(), 0
    for rec in plan.parsed:
        if rec["key"] in have:
            skipped += 1
            continue
        have.add(rec["key"])
        repo = repos.setdefault(rec["slug"], scope.repo_for_slug(rec["slug"]))
        batch += to_events(rec, repo, actor)
        added[(rec["account"], rec["type"])] += 1
        if len(batch) >= BATCH:
            store.append(batch, root)
            batch = []
    if batch:
        store.append(batch, root)
    return {"plan": plan, "added": added, "already": skipped, "repos": repos}

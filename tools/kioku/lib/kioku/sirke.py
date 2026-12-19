"""Sirke (formalized Circle Rule) queries, graph export, and legacy Circle import."""

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import gate, report, schema, store

CROCKFORD = store.CROCKFORD
VERDICT_STATUSES = {"go", "no-go"}
SPOKE_STATUSES = {"open", "running", "passed", "failed", "winner", "pruned", "merged-in", "parked"}
COMPARE_STATUSES = {"open", "passed", "failed", "closed"}
DECIDE_STATUSES = {"winner", "pruned", "merged-in", "parked", "closed", "go"}
ESCALATE_STATUSES = {"escalated", "parked"}


def _json_load(text: str | None, default):
    if not text:
        return default
    return json.loads(text)


def fact_dict(row: sqlite3.Row) -> dict:
    extra = _json_load(row["extra"], {})
    return {
        "id": row["id"],
        "kind": "fact",
        "type": row["type"],
        "name": row["name"],
        "description": row["description"],
        "body": row["body"],
        "account": row["account"],
        "repo": row["repo"],
        "status": row["status"],
        "retired": extra.get("retired"),
        "actor": extra.get("actor", ""),
        "source": extra.get("source"),
        "created": row["created"],
        "updated": row["updated"],
    }


def problem_dict(row: sqlite3.Row, aliases: list[str]) -> dict:
    extra = _json_load(row["extra"], {})
    return {
        "id": row["id"],
        "kind": "problem",
        "name": row["name"],
        "slug": extra.get("slug", ""),
        "notes": row["body"],
        "domain": extra.get("domain", ""),
        "opened_round": extra.get("opened_round", ""),
        "status": row["status"],
        "status_reason": extra.get("status_reason", ""),
        "cites": extra.get("cites", 0),
        "aliases": aliases,
        "account": row["account"],
        "repo": row["repo"],
        "actor": extra.get("actor", ""),
        "source": extra.get("source"),
        "created": row["created"],
        "updated": row["updated"],
    }


def attempt_dict(row: sqlite3.Row) -> dict:
    out = {k: row[k] for k in row.keys()}
    for key in ("files", "predicted"):
        out[key] = _json_load(out[key], [])
    out["accepted"] = bool(out["accepted"])
    out["backfilled"] = bool(out["backfilled"])
    out["observation"] = _json_load(out["observation"], None)
    out["state"] = "backfilled" if out["backfilled"] else (
        "observed" if out["observation"] else "pending"
    )
    return out


def fact_link_dict(row: sqlite3.Row) -> dict:
    return {
        "from_id": row["from_id"],
        "to_id": row["to_id"],
        "edge_type": row["edge_type"],
        "note": row["note"],
        "weight": float(row["weight"]),
        "account": row["account"],
        "repo": row["repo"],
        "actor": row["actor"],
        "created": row["created"],
        "updated": row["updated"],
    }


def sirke_loop_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "status": row["status"],
        "account": row["account"],
        "repo": row["repo"],
        "author": row["author"],
        "summary": row["summary"],
        "problem_id": row["problem_id"],
        "attempt_id": row["attempt_id"],
        "max_depth": row["max_depth"],
        "max_depth_seen": row["max_depth_seen"],
        "budget": row["budget"],
        "spoke_count": row["spoke_count"],
        "record_count": row["record_count"],
        "winner_record_id": row["winner_record_id"],
        "best_record_id": row["best_record_id"],
        "legacy_id": row["legacy_id"],
        "created": row["created"],
        "updated": row["updated"],
    }


def sirke_record_dict(row: sqlite3.Row) -> dict:
    axis = row["axis"]
    return {
        "id": row["id"],
        "sirke_id": row["sirke_id"],
        "parent_record_id": row["parent_record_id"],
        "op": row["op"],
        "kind": row["kind"],
        "depth": row["depth"],
        "axis": axis,
        "axis_label": gate.axis_label(axis),
        "status": row["status"],
        "author": row["author"],
        "summary": row["summary"],
        "findings": _json_load(row["findings"], []),
        "evidence": _json_load(row["evidence"], []),
        "assumption": row["assumption"],
        "scores": _json_load(row["scores"], None),
        "problem_id": row["problem_id"],
        "attempt_id": row["attempt_id"],
        "winner_record_id": row["winner_record_id"],
        "best_record_id": row["best_record_id"],
        "legacy_id": row["legacy_id"],
        "account": row["account"],
        "repo": row["repo"],
        "created": row["created"],
    }


def find_loop(
    con: sqlite3.Connection,
    ident: str,
    account: str,
    repo: str,
    all_scopes: bool = False,
) -> sqlite3.Row | None:
    if not ident or not ident.strip():
        return None
    row = con.execute("SELECT * FROM sirke_loops WHERE id = ?", (ident,)).fetchone()
    if row is not None:
        return row
    where, params = report.scope_clause(account, repo, all_scopes)
    return con.execute(
        f"""SELECT * FROM sirke_loops
            WHERE {where}
              AND (lower(trim(slug)) = lower(trim(?))
                   OR lower(trim(legacy_id)) = lower(trim(?)))
            ORDER BY updated DESC, id ASC LIMIT 1""",
        [*params, ident, ident],
    ).fetchone()


def build_tree(records: list[dict], root_id: str) -> dict | None:
    by_id = {r["id"]: {**r, "children": []} for r in records}
    root = by_id.get(root_id)
    for rec in records:
        pid = rec["parent_record_id"]
        if pid and pid in by_id:
            by_id[pid]["children"].append(by_id[rec["id"]])
    return root


def show_loop(
    con: sqlite3.Connection,
    ident: str,
    account: str,
    repo: str,
    all_scopes: bool = False,
) -> dict | None:
    loop_row = find_loop(con, ident, account, repo, all_scopes)
    if loop_row is None:
        return None
    rec_rows = con.execute(
        "SELECT * FROM sirke_records WHERE sirke_id = ? ORDER BY created ASC, id ASC",
        (loop_row["id"],),
    ).fetchall()
    records = [sirke_record_dict(r) for r in rec_rows]
    return {
        "loop": sirke_loop_dict(loop_row),
        "records": records,
        "tree": build_tree(records, loop_row["id"]),
    }


def list_loops(
    con: sqlite3.Connection,
    account: str,
    repo: str,
    *,
    all_scopes: bool = False,
    status: str | None = None,
    problem_id: str | None = None,
    limit: int = 50,
) -> list[dict]:
    where, params = report.scope_clause(account, repo, all_scopes)
    clauses = [where]
    args = list(params)
    if status:
        clauses.append("status = ?")
        args.append(status)
    if problem_id:
        clauses.append("problem_id = ?")
        args.append(problem_id)
    sql = f"""SELECT * FROM sirke_loops WHERE {' AND '.join(clauses)}
              ORDER BY updated DESC, id ASC LIMIT ?"""
    args.append(max(1, limit))
    return [sirke_loop_dict(r) for r in con.execute(sql, args).fetchall()]


def format_tree(node: dict | None, indent: int = 0) -> list[str]:
    if node is None:
        return []
    pad = "  " * indent
    axis_part = f" [{node['axis']} {node['axis_label']}]" if node["axis"] else ""
    line = (
        f"{pad}- {node['id']} ({node['kind']} d={node['depth']}){axis_part} "
        f"[{node['status']}] {node['author']}: {node['summary']}"
    )
    lines = [line]
    for child in node.get("children", []):
        lines.extend(format_tree(child, indent + 1))
    return lines


def graph_payload(
    con: sqlite3.Connection,
    account: str,
    repo: str,
    *,
    all_scopes: bool = False,
) -> dict:
    where, params = report.scope_clause(account, repo, all_scopes)
    alias_map: dict[str, list[str]] = {}
    for alias, target in con.execute("SELECT alias, target FROM aliases ORDER BY alias"):
        alias_map.setdefault(target, []).append(alias)

    fact_rows = con.execute(
        f"SELECT * FROM records WHERE kind = 'fact' AND {where} ORDER BY updated DESC, id ASC",
        params,
    ).fetchall()
    problem_rows = con.execute(
        f"""SELECT * FROM records
            WHERE kind = 'problem' AND status != 'merged' AND {where}
            ORDER BY updated DESC, id ASC""",
        params,
    ).fetchall()
    attempt_rows = con.execute(
        f"SELECT * FROM attempts WHERE {where} ORDER BY created ASC, id ASC",
        params,
    ).fetchall()
    link_rows = con.execute(
        f"SELECT * FROM fact_links WHERE {where} ORDER BY from_id, to_id, edge_type",
        params,
    ).fetchall()
    loop_rows = con.execute(
        f"SELECT * FROM sirke_loops WHERE {where} ORDER BY updated DESC, id ASC",
        params,
    ).fetchall()
    rec_rows = con.execute(
        f"""SELECT * FROM sirke_records
            WHERE sirke_id IN (SELECT id FROM sirke_loops WHERE {where})
            ORDER BY created ASC, id ASC""",
        params,
    ).fetchall()

    return {
        "schemaVersion": 1,
        "scope": {
            "account": account,
            "repo": repo,
            "allScopes": all_scopes,
        },
        "facts": [fact_dict(r) for r in fact_rows],
        "problems": [problem_dict(r, alias_map.get(r["id"], [])) for r in problem_rows],
        "attempts": [attempt_dict(r) for r in attempt_rows],
        "factLinks": [fact_link_dict(r) for r in link_rows],
        "sirkeLoops": [sirke_loop_dict(r) for r in loop_rows],
        "sirkeRecords": [sirke_record_dict(r) for r in rec_rows],
    }


# ---------------------------------------------------------------- legacy import

def _det_id(letter: str, seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    val = int.from_bytes(digest[:10], "big")
    chars = []
    for _ in range(16):
        chars.append(CROCKFORD[val & 31])
        val >>= 5
    return f"import.{letter}-{''.join(reversed(chars))}"


def _parse_legacy_ts(raw: str | None, last_dt: datetime | None) -> tuple[str, datetime]:
    dt = None
    if isinstance(raw, str) and raw.strip():
        text = raw.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            dt = parsed.astimezone(timezone.utc)
        except ValueError:
            dt = None
    if dt is None:
        dt = (last_dt + timedelta(microseconds=1)) if last_dt else datetime(
            2026, 1, 1, tzinfo=timezone.utc
        )
    elif last_dt is not None and dt <= last_dt:
        dt = last_dt + timedelta(microseconds=1)
    return dt.strftime(schema.TS_FORMAT), dt


def _clean_str_list(items) -> list[str]:
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if isinstance(item, str) and gate.clean(item):
            out.append(item.strip())
    return out


def _clamp_depth(value) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return max(0, min(3, value))
    return 0


def _collect_jsonl_files(records_dir: Path) -> list[Path]:
    if records_dir.is_file() and records_dir.suffix == ".jsonl":
        return [records_dir]
    if (records_dir / "records").is_dir():
        nested = sorted((records_dir / "records").glob("*.jsonl"))
        if nested:
            return nested
    return sorted(records_dir.glob("*.jsonl"))


def _make_import_event(
    op: str,
    *,
    eid: str,
    ts: str,
    actor: str,
    account: str,
    repo: str,
    **fields,
) -> dict:
    return {
        "v": 1,
        "eid": eid,
        "ts": ts,
        "host": "import",
        "op": op,
        "actor": actor,
        "account": account,
        "repo": repo,
        **fields,
    }


def _convert_legacy_file(
    path: Path,
    *,
    account: str,
    repo: str,
    actor: str,
    warnings: list[str],
) -> tuple[list[dict], int, int]:
    raw_records: list[dict] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError as err:
            warnings.append(f"{path.name}:{line_no}: invalid JSON ({err})")
            continue
        if not isinstance(obj, dict):
            warnings.append(f"{path.name}:{line_no}: expected JSON object")
            continue
        raw_records.append(obj)

    if not raw_records:
        return [], 0, 0

    circle_id = str(raw_records[0].get("circle") or path.stem).strip() or path.stem
    sirke_id = _det_id("S", f"circle:{circle_id}")
    id_map: dict[str, str] = {}
    for idx, rec in enumerate(raw_records):
        kind = str(rec.get("kind") or "spoke").strip().lower()
        legacy_rec_id = str(rec.get("id") or f"{circle_id}/r{idx}").strip()
        if kind == "circle":
            id_map[legacy_rec_id] = sirke_id
        else:
            id_map[legacy_rec_id] = _det_id("R", f"circle-rec:{circle_id}:{legacy_rec_id}")
    used_axes: dict[str, set[str]] = {}
    events: list[dict] = []
    last_dt: datetime | None = None

    has_root = any(r.get("kind") == "circle" for r in raw_records)
    if not has_root:
        first_ts, last_dt = _parse_legacy_ts(raw_records[0].get("at"), None)
        first_author = str(raw_records[0].get("author") or actor).strip()
        if not gate.clean(first_author):
            first_author = actor
        open_ev = _make_import_event(
            "sirke.open",
            eid=_det_id("E", f"circle-open:{circle_id}"),
            ts=first_ts,
            actor=actor,
            account=account,
            repo=repo,
            sirke_id=sirke_id,
            title=circle_id,
            slug=circle_id,
            author=first_author,
            summary=f"Imported legacy Circle {circle_id}",
            legacy_id=circle_id,
        )
        events.append(open_ev)

    for idx, rec in enumerate(raw_records):
        kind = str(rec.get("kind") or "spoke").strip().lower()
        legacy_rec_id = str(rec.get("id") or f"{circle_id}/r{idx}").strip()
        ts, last_dt = _parse_legacy_ts(rec.get("at"), last_dt)
        author = str(rec.get("author") or actor).strip()
        if not gate.clean(author):
            author = actor
        summary = str(rec.get("summary") or f"Imported {kind} {legacy_rec_id}").strip()
        if not gate.clean(summary):
            summary = f"Imported {kind} {legacy_rec_id}"
        depth = _clamp_depth(rec.get("depth", 0))
        findings = _clean_str_list(rec.get("findings"))
        evidence = _clean_str_list(rec.get("evidence"))
        assumption = str(rec.get("assumption") or "").strip() if rec.get("assumption") else ""
        legacy_parent = rec.get("parent")
        parent_id = id_map.get(str(legacy_parent), sirke_id) if legacy_parent else sirke_id

        if kind == "circle":
            id_map[legacy_rec_id] = sirke_id
            ev = _make_import_event(
                "sirke.open",
                eid=_det_id("E", f"circle-open:{circle_id}"),
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                sirke_id=sirke_id,
                title=summary[:120] or circle_id,
                slug=circle_id,
                author=author,
                summary=summary,
                depth=0,
                status="open",
                assumption=assumption,
                findings=findings,
                evidence=evidence,
                legacy_id=legacy_rec_id,
            )
            events.append(ev)
            continue

        rec_id = _det_id("R", f"circle-rec:{circle_id}:{legacy_rec_id}")
        eid = _det_id("E", f"circle-ev:{circle_id}:{legacy_rec_id}")
        id_map[legacy_rec_id] = rec_id
        raw_status = str(rec.get("status") or "").strip().lower()

        if kind == "verdict":
            status = raw_status if raw_status in VERDICT_STATUSES else "no-go"
            if not evidence:
                evidence = [f"legacy-import:{legacy_rec_id}"]
            ev = _make_import_event(
                "sirke.verdict",
                eid=eid,
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                id=rec_id,
                sirke_id=sirke_id,
                parent_record_id=parent_id,
                status=status,
                depth=depth,
                author=author,
                summary=summary,
                findings=findings,
                evidence=evidence,
                assumption=assumption,
                legacy_id=legacy_rec_id,
            )
        elif kind in ("spoke", "idea", "turn", "postmortem"):
            status = raw_status if raw_status in SPOKE_STATUSES else "open"
            try:
                axis = gate.normalize_axis(rec.get("axis"))
            except ValueError:
                warnings.append(f"{path.name}: {legacy_rec_id} unrecognized axis {rec.get('axis')!r}")
                axis = ""
            eff_kind = kind
            bucket = f"{parent_id}|{depth}|{eff_kind}"
            siblings = used_axes.setdefault(bucket, set())
            if eff_kind in ("spoke", "idea") and gate.sirke_axis_refusal(eff_kind, depth, axis, siblings):
                warnings.append(
                    f"{path.name}: {legacy_rec_id} ({eff_kind} d={depth} axis={axis!r}) "
                    "downgraded to kind='turn' to satisfy axis invariant"
                )
                eff_kind = "turn"
            elif axis and eff_kind in ("spoke", "idea"):
                siblings.add(axis)
            ev = _make_import_event(
                "sirke.spoke",
                eid=eid,
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                id=rec_id,
                sirke_id=sirke_id,
                parent_record_id=parent_id,
                kind=eff_kind,
                depth=depth,
                axis=axis,
                status=status,
                author=author,
                summary=summary,
                assumption=assumption,
                findings=findings,
                evidence=evidence,
                legacy_id=legacy_rec_id,
            )
        elif kind == "comparison":
            status = raw_status if raw_status in COMPARE_STATUSES else "closed"
            if not evidence:
                evidence = [f"legacy-import:{legacy_rec_id}"]
            scores = rec.get("scores")
            if not isinstance(scores, dict) or not scores:
                scores = {"legacy": {"imported": True}}
            ev = _make_import_event(
                "sirke.compare",
                eid=eid,
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                id=rec_id,
                sirke_id=sirke_id,
                parent_record_id=parent_id,
                depth=depth,
                status=status,
                author=author,
                summary=summary,
                evidence=evidence,
                scores=scores,
                findings=findings,
                assumption=assumption,
                legacy_id=legacy_rec_id,
            )
        elif kind == "decision":
            status = raw_status if raw_status in DECIDE_STATUSES else "closed"
            if not evidence:
                evidence = [f"legacy-import:{legacy_rec_id}"]
            extra_fields = {}
            if isinstance(rec.get("scores"), dict):
                extra_fields["scores"] = rec["scores"]
            legacy_winner = rec.get("winner_record_id")
            if legacy_winner and str(legacy_winner) in id_map and id_map[str(legacy_winner)] != sirke_id:
                extra_fields["winner_record_id"] = id_map[str(legacy_winner)]
            ev = _make_import_event(
                "sirke.decide",
                eid=eid,
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                id=rec_id,
                sirke_id=sirke_id,
                parent_record_id=parent_id,
                depth=depth,
                status=status,
                author=author,
                summary=summary,
                evidence=evidence,
                findings=findings,
                assumption=assumption,
                legacy_id=legacy_rec_id,
                **extra_fields,
            )
        elif kind == "escalation":
            status = raw_status if raw_status in ESCALATE_STATUSES else "escalated"
            if not evidence:
                evidence = [f"legacy-import:{legacy_rec_id}"]
            extra_fields = {}
            legacy_best = rec.get("best_record_id")
            if legacy_best and str(legacy_best) in id_map and id_map[str(legacy_best)] != sirke_id:
                extra_fields["best_record_id"] = id_map[str(legacy_best)]
            ev = _make_import_event(
                "sirke.escalate",
                eid=eid,
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                id=rec_id,
                sirke_id=sirke_id,
                parent_record_id=parent_id,
                depth=depth,
                status=status,
                author=author,
                summary=summary,
                evidence=evidence,
                findings=findings,
                assumption=assumption,
                legacy_id=legacy_rec_id,
                **extra_fields,
            )
        else:
            warnings.append(f"{path.name}: {legacy_rec_id} unknown kind {kind!r}, mapped to turn")
            ev = _make_import_event(
                "sirke.spoke",
                eid=eid,
                ts=ts,
                actor=actor,
                account=account,
                repo=repo,
                id=rec_id,
                sirke_id=sirke_id,
                parent_record_id=parent_id,
                kind="turn",
                depth=depth,
                axis="",
                status=raw_status if raw_status in SPOKE_STATUSES else "open",
                author=author,
                summary=summary,
                assumption=assumption,
                findings=findings,
                evidence=evidence,
                legacy_id=legacy_rec_id,
            )
        events.append(ev)

    return events, 1, len(events)


def import_circle(
    records_dir: Path,
    *,
    account: str,
    repo: str,
    actor: str,
    root: Path | None = None,
    dry_run: bool = False,
) -> dict:
    """Import legacy Circle JSONL files idempotently into kioku's event log."""
    files = _collect_jsonl_files(records_dir)
    existing_events, _ = store.read_events(root)
    seen_eids = {e["eid"] for e in existing_events}

    warnings: list[str] = []
    pending_events: list[dict] = []
    loops_total = 0
    records_total = 0
    skipped = 0

    for path in files:
        file_events, loops, records = _convert_legacy_file(
            path, account=account, repo=repo, actor=actor, warnings=warnings
        )
        loops_total += loops
        records_total += records
        for ev in file_events:
            schema.validate(ev)
            if ev["eid"] in seen_eids:
                skipped += 1
            else:
                seen_eids.add(ev["eid"])
                pending_events.append(ev)

    written = 0
    if pending_events and not dry_run:
        store.append(pending_events, root)
        written = len(pending_events)
    elif dry_run:
        written = 0

    return {
        "files": len(files),
        "loopsFound": loops_total,
        "recordsFound": records_total,
        "eventsReady": len(pending_events),
        "eventsWritten": written,
        "skippedExisting": skipped,
        "dryRun": dry_run,
        "warnings": warnings,
    }

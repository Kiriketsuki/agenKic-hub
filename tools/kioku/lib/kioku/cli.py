"""kioku: command line front end for the kioku store."""

import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import gate, index, report, schema, scope, sirke, store

USAGE_EXIT = 2


def _csv(text: str | None) -> list[str]:
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def _multi_csv(items: list[str] | None) -> list[str]:
    out: list[str] = []
    for item in items or []:
        out.extend(_csv(item))
    return out


def _clean_items(items: list[str] | None) -> list[str]:
    return [x.strip() for x in (items or []) if x and x.strip()]


def _print_json(data: dict) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _event(args, op: str, **fields) -> dict:
    return store.make_event(op, actor=args.actor or scope.agent(), account=args.account,
                            repo=args.repo, **fields)


def _write(*events: dict) -> None:
    store.append(list(events))


def _row(con, ident: str):
    target = con.execute("SELECT target FROM aliases WHERE alias = ?", (ident,)).fetchone()
    ident = target[0] if target else ident
    return con.execute("SELECT * FROM records WHERE id = ?", (ident,)).fetchone()


def _looks_like_record_id(ident: str) -> bool:
    return re.fullmatch(r"[a-z0-9][a-z0-9-]*\.[AEFPRS]-[0-9a-z]+", ident, re.I | re.ASCII) is not None


def _find_open_problem_by_slug(con: sqlite3.Connection, account: str, repo: str,
                               slug: str) -> sqlite3.Row | None:
    return con.execute("""
        SELECT * FROM records
        WHERE kind = 'problem' AND status = 'open' AND account = ? AND repo = ?
          AND (lower(trim(json_extract(extra, '$.slug'))) = lower(trim(?))
               OR lower(trim(name)) = lower(trim(?)))
        ORDER BY updated DESC, id ASC LIMIT 1
    """, (account, repo, slug, slug)).fetchone()


def _fail(text: str) -> int:
    print(f"kioku: {text}", file=sys.stderr)
    return USAGE_EXIT


def cmd_read(args, con) -> int:
    text = report.build(con, args.account, args.repo, store.store_dir(), report.hub_root(),
                        max_chars=10**9 if args.full else report.MAX_CHARS,
                        all_scopes=args.all_scopes)
    print(text)
    return 0


def _text_hits(query: str, eligible: str, params: list) -> tuple[str, list]:
    """Score each record once, using only attempts that pass the caller's filters."""
    term = _fts_query(query)
    sql = f"""
        SELECT problem, min(score) AS score FROM (
            SELECT r.id AS problem, bm25(records_fts) AS score
            FROM records_fts JOIN records r ON r.rowid = records_fts.rowid
            WHERE records_fts MATCH ?
            UNION ALL
            SELECT a.problem, bm25(attempts_fts)
            FROM attempts_fts JOIN attempts a ON a.rowid = attempts_fts.rowid
            WHERE attempts_fts MATCH ? AND {eligible}
        ) GROUP BY problem"""
    return sql, [term, term, *params]


def search(con, query: str, account: str, repo: str, all_scopes: bool = False,
           kind: str | None = None, limit: int = 5) -> list:
    """Return records ranked by bm25 for the free-text query, within scope."""
    where, params = report.scope_clause(account, repo, all_scopes)
    hits, values = _text_hits(query, where, params)
    kind_sql = "AND r.kind = ?" if kind else ""
    sql = f"""SELECT r.id, r.kind, r.type, r.name, r.repo, r.status, hits.score
              FROM ({hits}) hits JOIN records r ON r.id = hits.problem
              WHERE {where} {kind_sql}
              ORDER BY hits.score, r.id LIMIT ?"""
    args = [*values, *params, *([kind] if kind else []), limit]
    return con.execute(sql, args).fetchall()


def cmd_search(args, con) -> int:
    rows = search(con, args.query, args.account, args.repo, args.all_scopes, args.kind,
                  args.limit)
    for r in rows:
        print(f"{r['id']}  {r['kind']}/{r['type']}  [{r['repo']}] {r['status']}  {r['name'][:120]}")
    if not rows:
        print("no match")
    return 0


def _fts_query(text: str) -> str:
    """Turn free text into an OR query of quoted terms, so bm25 ranks overlap."""
    terms = [t for t in "".join(c if c.isalnum() else " " for c in text).split() if len(t) > 1]
    return " OR ".join(f'"{t}"' for t in terms) or '""'


BRIEF_LINES = 25
FAILED = """(json_array_length(observation, '$.missed') > 0 OR
             json_extract(observation, '$.passed') < json_extract(observation, '$.total'))"""


def _hits(files: list[str], query: str, eligible: str, params: list) -> tuple[str, list]:
    """Return problem candidates from either signal, before the result limit."""
    sources, values = [], []
    if files:
        # The range from "dir/" to "dir0" covers all descendants in the path index.
        sources.append(f"""
            SELECT problem, max(1 + (af.path = f.value)), 0
            FROM json_each(?) f CROSS JOIN attempt_files af
            JOIN attempts ON attempts.id = attempt_id
            WHERE (af.path = f.value OR (af.path >= f.value || '/' AND af.path < f.value || '0'))
              AND {eligible}
            GROUP BY problem""")
        values.extend([json.dumps([p.rstrip("/") for p in files]), *params])
    if query:
        hits, args = _text_hits(query, eligible, params)
        sources.append(f"SELECT problem, 0, score FROM ({hits})")
        values.extend(args)
    if not sources:
        sources.append("SELECT id, 0, 0 FROM records")
    return " UNION ALL ".join(sources), values


def _compact(items: list[str]) -> str:
    text = " ".join(", ".join(dict.fromkeys(items)).split())
    return text if len(text) <= 100 else text[:97] + "..."


def _digest(row: sqlite3.Row, attempts: sqlite3.Cursor) -> str:
    fields = {"axes": [], "refuted": [], "missed": [], "fixed": []}
    for axis, assumption, observation, failed in attempts:
        if axis:
            fields["axes"].append(axis)
        if failed and assumption:
            fields["refuted"].append(assumption)
        if observation:
            outcome = json.loads(observation)
            for key in ("missed", "fixed"):
                fields[key].extend(outcome[key])
    parts = [row["id"], _compact([row["name"]])]
    parts.extend(f"{k}={_compact(v)}" for k, v in fields.items() if v)
    return " | ".join(parts)


def brief(con: sqlite3.Connection, account: str, repo: str, *, files: list[str],
          query: str = "", failed_only: bool = False, limit: int = 5,
          all_scopes: bool = False) -> str:
    """Rank combined hits first, then exact paths, directories and BM25."""
    where, params = report.scope_clause(account, repo, all_scopes)
    eligible = f"{where} AND {FAILED}" if failed_only else where
    sources, values = _hits(files, query, eligible, params)
    sql = f"""
        WITH hits(problem, overlap, score) AS ({sources})
        SELECT r.id, r.name FROM hits JOIN records r ON r.id = hits.problem
        WHERE r.kind = 'problem' AND r.status != 'merged' AND {where}
          AND EXISTS (SELECT 1 FROM attempts WHERE problem = r.id AND {eligible})
        GROUP BY r.id
        ORDER BY count(*) DESC, max(overlap) DESC, min(score), r.updated DESC, r.id
        LIMIT ?"""
    rows = con.execute(sql, [*values, *params, *params, min(BRIEF_LINES, max(0, limit))])
    history = f"""SELECT axis, assumption, observation, {FAILED} FROM attempts
                  WHERE problem = ? AND {eligible} ORDER BY created DESC, id"""
    return "\n".join(_digest(row, con.execute(history, [row["id"], *params])) for row in rows)


def cmd_brief(args: argparse.Namespace) -> int:
    try:
        with closing(index.open_brief(store.store_dir())) as con:
            digest = brief(con, args.account, args.repo, files=_csv(args.files),
                           query=args.query, failed_only=args.failed_only,
                           limit=args.limit, all_scopes=args.all_scopes)
    except (index.Busy, OSError, sqlite3.Error):
        print("kioku brief: store unavailable or locked", file=sys.stderr)
        return 0
    if digest:
        print(digest)
    return 0


def cmd_show(args, con) -> int:
    row = _row(con, args.id)
    if row is None:
        attempt = con.execute("SELECT * FROM attempts WHERE id = ?", (args.id,)).fetchone()
        if attempt is not None:
            print(json.dumps(_attempt_dict(attempt), indent=2, ensure_ascii=False))
            return 0
        loop_data = sirke.show_loop(con, args.id, args.account, args.repo, args.all_scopes)
        if loop_data is not None:
            _print_json(loop_data)
            return 0
        rec = con.execute("SELECT * FROM sirke_records WHERE id = ?", (args.id,)).fetchone()
        if rec is not None:
            _print_json(sirke.sirke_record_dict(rec))
            return 0
        return _fail(f"no record {args.id}")
    out = {k: row[k] for k in row.keys() if k != "extra"} | json.loads(row["extra"])
    if row["kind"] == "problem":
        rows = con.execute("SELECT * FROM attempts WHERE problem = ? ORDER BY created",
                           (row["id"],)).fetchall()
        out["attempts"] = [_attempt_dict(a) for a in rows]
        out["aliases"] = [a[0] for a in con.execute(
            "SELECT alias FROM aliases WHERE target = ?", (row["id"],))]
    link_rows = con.execute(
        """SELECT * FROM fact_links WHERE from_id = ? OR to_id = ?
           ORDER BY from_id, to_id, edge_type""",
        (row["id"], row["id"]),
    ).fetchall()
    if link_rows:
        out["links"] = [sirke.fact_link_dict(r) for r in link_rows]
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def _attempt_dict(row) -> dict:
    out = {k: row[k] for k in row.keys()}
    for key in ("files", "predicted"):
        out[key] = json.loads(out[key])
    out["observation"] = json.loads(out["observation"]) if out["observation"] else None
    out["state"] = "backfilled" if out["backfilled"] else (
        "observed" if out["observation"] else "pending")
    return out


def cmd_cite(args, con) -> int:
    if args.new:
        pid = store.new_id("P")
        _write(_event(args, "problem.open", id=pid, name=args.new, notes=args.notes or "",
                      domain=args.domain or args.repo, opened_round=store.now_ts()[:10]))
        print(pid)
        return 0
    if not args.id:
        return _fail("cite needs a problem ID, slug or --new NAME")
    row = _row(con, args.id)
    if row is None and args.id.strip():
        row = _find_open_problem_by_slug(con, args.account, args.repo, args.id.strip())
    if row is None or row["kind"] != "problem":
        return _fail(f'no problem {args.id}. Run kioku cite --new "<cause>".')
    _write(_event(args, "problem.cite", problem=row["id"], note=args.note or ""))
    print(f"{row['id']}  {row['name']}")
    return 0


def cmd_predict(args, con) -> int:
    ident = (args.problem or "").strip()
    name = (args.new or "").strip()
    if not (ident or name) or (args.new is not None and not name):
        return _fail("predict needs a problem ID, slug or --new NAME")

    row = _row(con, ident) if ident else None
    if row is not None and args.new is not None:
        return _fail("cannot combine an existing record ID with --new NAME")
    if (row is not None and row["kind"] != "problem") or (row is None and _looks_like_record_id(ident)):
        return _fail(f"no problem {ident}. Run kioku read to list IDs, or pass a slug or --new NAME.")
    if row is None and ident:
        row = _find_open_problem_by_slug(con, args.account, args.repo, ident)

    events = []
    if row is None:
        pid = store.new_id("P")
        opened = _event(args, "problem.open", id=pid, name=name or ident,
                        domain=args.domain or args.repo, opened_round=store.now_ts()[:10])
        if ident:
            opened["slug"] = ident
        events.append(opened)
    else:
        pid = row["id"]

    aid = store.new_id("A")
    events.append(_event(args, "attempt.add", id=aid, problem=pid,
                         author=args.author or scope.agent(), round=args.round or store.now_ts()[:10],
                         sample=args.sample or "", accepted=True, backfilled=False, what=args.what,
                         axis=args.axis, assumption=args.assumption,
                         files=_csv(args.files), predicted=_csv(args.predicted),
                         domain=args.domain or args.repo))
    _write(*events)
    if row is None:
        suffix = f" for {ident}" if ident else ""
        print(f"kioku: opened {pid}{suffix}", file=sys.stderr)
    print(aid)
    return 0


def cmd_observe(args, con) -> int:
    attempt = con.execute("SELECT * FROM attempts WHERE id = ?", (args.attempt,)).fetchone()
    if attempt is None:
        return _fail(f"no attempt {args.attempt}")
    reason = gate.refusal(attempt["author"], args.judge, args.evidence)
    if reason:
        return _fail(f"refused: {reason}")
    if attempt["observation"]:
        return _fail(f"refused: {args.attempt} already has an observation")
    _write(_event(args, "attempt.observe", attempt=args.attempt, judge=args.judge,
                  evidence=args.evidence, fixed=_csv(args.fixed), missed=_csv(args.missed),
                  passed=args.passed, total=args.total))
    print(f"observed {args.attempt}")
    return 0


def cmd_pending(args, con) -> int:
    rows = report.pending(con, args.account, args.repo, args.all_scopes)
    for a in rows:
        print(f"{a['id']}  {a['problem']}  age={report._age(a['created'])}  "
              f"author={a['author']}  {a['what'][:100]}")
    print(f"{len(rows)} pending")
    return 0


def cmd_fact(args, con) -> int:
    if args.action == "add":
        fid = store.new_id("F")
        ev = _event(args, "fact.put", id=fid, type=args.type, name=args.name,
                    description=args.description or "", body=args.body)
        _write(ev)
        if args.json:
            _print_json({"op": "fact.put", "eid": ev["eid"], "id": fid, "type": args.type,
                         "name": args.name, "description": args.description or "", "body": args.body})
        else:
            print(fid)
    elif args.action == "retire":
        row = _row(con, args.id)
        if row is None or row["kind"] != "fact":
            return _fail(f"no fact {args.id}. Run `kioku fact list` to see fact IDs.")
        ev = _event(args, "fact.retire", id=args.id, reason=args.reason)
        _write(ev)
        if args.json:
            _print_json({"op": "fact.retire", "eid": ev["eid"], "id": args.id, "reason": args.reason})
        else:
            print(f"retired {args.id}")
    elif args.action == "link":
        src = _row(con, args.from_id)
        if src is None or src["kind"] not in ("fact", "problem"):
            return _fail(f"no fact or problem {args.from_id}")
        dst = _row(con, args.to_id)
        if dst is None or dst["kind"] not in ("fact", "problem"):
            return _fail(f"no fact or problem {args.to_id}")
        reason = gate.fact_link_refusal(src["id"], dst["id"])
        if reason:
            return _fail(f"refused: {reason}")
        if args.weight is not None and args.weight < 0:
            return _fail("refused: weight must be >= 0")
        fields = {"from_id": src["id"], "to_id": dst["id"], "edge_type": args.type}
        if args.note is not None:
            fields["note"] = args.note
        if args.weight is not None:
            fields["weight"] = args.weight
        ev = _event(args, "fact.link", **fields)
        _write(ev)
        if args.json:
            _print_json({
                "op": "fact.link", "eid": ev["eid"], "from_id": src["id"],
                "to_id": dst["id"], "edge_type": args.type,
                "note": args.note or "", "weight": 1.0 if args.weight is None else float(args.weight),
            })
        else:
            print(f"linked {src['id']} -[{args.type}]-> {dst['id']}")
    elif args.action == "unlink":
        src = _row(con, args.from_id)
        if src is None or src["kind"] not in ("fact", "problem"):
            return _fail(f"no fact or problem {args.from_id}")
        dst = _row(con, args.to_id)
        if dst is None or dst["kind"] not in ("fact", "problem"):
            return _fail(f"no fact or problem {args.to_id}")
        existing = con.execute(
            "SELECT 1 FROM fact_links WHERE from_id = ? AND to_id = ? AND edge_type = ?",
            (src["id"], dst["id"], args.type),
        ).fetchone()
        if existing is None:
            return _fail(f"no link {src['id']} -[{args.type}]-> {dst['id']}")
        fields = {"from_id": src["id"], "to_id": dst["id"], "edge_type": args.type}
        if args.reason:
            fields["reason"] = args.reason
        ev = _event(args, "fact.unlink", **fields)
        _write(ev)
        if args.json:
            _print_json({
                "op": "fact.unlink", "eid": ev["eid"], "from_id": src["id"],
                "to_id": dst["id"], "edge_type": args.type, "reason": args.reason or "",
            })
        else:
            print(f"unlinked {src['id']} -[{args.type}]-> {dst['id']}")
    else:
        where, params = report.scope_clause(args.account, args.repo, args.all_scopes)
        rows = con.execute(
            f"SELECT * FROM records WHERE kind='fact' AND status='active' "
            f"AND {where} ORDER BY updated DESC",
            params,
        ).fetchall()
        if args.json:
            _print_json({"facts": [sirke.fact_dict(r) for r in rows]})
        else:
            for r in rows:
                print(f"{r['id']}  {r['type']}  [{r['repo']}] {r['name']}: {r['description'][:100]}")
    return 0


def cmd_graph(args, con) -> int:
    payload = sirke.graph_payload(con, args.account, args.repo, all_scopes=args.all_scopes)
    if args.json:
        _print_json(payload)
    else:
        print(
            f"facts={len(payload['facts'])} problems={len(payload['problems'])} "
            f"attempts={len(payload['attempts'])} fact_links={len(payload['factLinks'])} "
            f"sirke_loops={len(payload['sirkeLoops'])} sirke_records={len(payload['sirkeRecords'])}"
        )
    return 0


def _resolve_sirke_links(con: sqlite3.Connection, args) -> tuple[str | None, dict]:
    extra: dict = {}
    if getattr(args, "problem", None):
        row = _row(con, args.problem)
        if row is None or row["kind"] != "problem":
            return f"no problem {args.problem}", {}
        extra["problem_id"] = row["id"]
    if getattr(args, "attempt", None):
        att = con.execute("SELECT * FROM attempts WHERE id = ?", (args.attempt,)).fetchone()
        if att is None:
            return f"no attempt {args.attempt}", {}
        if "problem_id" in extra and att["problem"] != extra["problem_id"]:
            return (
                f"attempt {args.attempt} belongs to problem {att['problem']}, "
                f"not {extra['problem_id']}"
            ), {}
        extra["attempt_id"] = att["id"]
        if "problem_id" not in extra:
            extra["problem_id"] = att["problem"]
    return None, extra


def _reject_json_constant(constant: str):
    raise ValueError(f"non-RFC-8259 constant {constant!r} is not allowed")


def _parse_scores_json(raw: str | None) -> tuple[str | None, dict | None]:
    if raw is None:
        return None, None
    try:
        parsed = json.loads(raw, parse_constant=_reject_json_constant)
    except ValueError as err:
        return f"invalid --scores JSON: {err}", None
    if not isinstance(parsed, dict):
        return "--scores must be a JSON object", None
    return None, parsed


def _sirke_parent(con: sqlite3.Connection, loop_row: sqlite3.Row, parent_arg: str | None) -> tuple[str | None, str | None]:
    if not parent_arg:
        return None, loop_row["id"]
    rec = con.execute("SELECT * FROM sirke_records WHERE id = ?", (parent_arg,)).fetchone()
    if rec is None:
        return f"no sirke record {parent_arg}", None
    if rec["sirke_id"] != loop_row["id"]:
        return f"parent {parent_arg} belongs to loop {rec['sirke_id']}, not {loop_row['id']}", None
    return None, rec["id"]


def cmd_sirke(args, con) -> int:
    action = args.sirke_action
    if action == "import-circle":
        target = Path(args.records_dir)
        if not target.exists():
            return _fail(f"path not found: {target}")
        result = sirke.import_circle(
            target,
            account=args.account,
            repo=args.repo,
            actor=args.actor or scope.agent(),
            root=store.store_dir(),
            dry_run=args.dry_run,
        )
        if args.json:
            _print_json(result)
        else:
            print(
                f"files={result['files']} loops={result['loopsFound']} "
                f"records={result['recordsFound']} written={result['eventsWritten']} "
                f"skipped={result['skippedExisting']} warnings={len(result['warnings'])}"
            )
            for w in result["warnings"]:
                print(f"WARN {w}", file=sys.stderr)
        return 0

    if action == "list":
        problem_filter = args.problem
        if problem_filter:
            alias = con.execute("SELECT target FROM aliases WHERE alias = ?",
                                (problem_filter,)).fetchone()
            if alias:
                problem_filter = alias[0]
        loops = sirke.list_loops(
            con, args.account, args.repo, all_scopes=args.all_scopes,
            status=args.status, problem_id=problem_filter, limit=args.limit,
        )
        if args.json:
            _print_json({"loops": loops})
        else:
            for lp in loops:
                print(
                    f"{lp['id']}  [{lp['repo']}] {lp['status']}  "
                    f"spokes={lp['spoke_count']}/{lp['budget']} d={lp['max_depth_seen']}  "
                    f"{lp['title'][:100]}"
                )
            if not loops:
                print("0 sirke loops")
        return 0

    if action == "show":
        data = sirke.show_loop(con, args.id, args.account, args.repo, args.all_scopes)
        if data is None:
            return _fail(f"no sirke loop {args.id}")
        if args.json:
            _print_json(data)
        else:
            lp = data["loop"]
            print(
                f"{lp['id']} [{lp['status']}] {lp['title']} "
                f"(spokes={lp['spoke_count']}/{lp['budget']}, records={lp['record_count']})"
            )
            for line in sirke.format_tree(data["tree"]):
                print(line)
        return 0

    if action == "open":
        err, link_fields = _resolve_sirke_links(con, args)
        if err:
            return _fail(err)
        sid = store.new_id("S")
        fields = {
            "sirke_id": sid,
            "title": args.title,
            "author": args.author or scope.agent(),
            "summary": args.summary,
            "depth": 0,
            "status": "open",
            "max_depth": args.max_depth,
            "budget": args.budget,
            **link_fields,
        }
        if args.slug:
            fields["slug"] = args.slug
        if args.assumption:
            fields["assumption"] = args.assumption
        findings = _multi_csv(args.findings)
        if findings:
            fields["findings"] = findings
        evidence = _clean_items(args.evidence)
        if evidence:
            fields["evidence"] = evidence
        ev = _event(args, "sirke.open", **fields)
        _write(ev)
        if args.json:
            _print_json({"op": "sirke.open", "eid": ev["eid"], "sirke_id": sid, "status": "open"})
        else:
            print(sid)
        return 0

    loop_row = sirke.find_loop(con, args.sirke_id, args.account, args.repo, args.all_scopes)
    if loop_row is None:
        return _fail(f"no sirke loop {args.sirke_id}")
    if args.depth > loop_row["max_depth"]:
        return _fail(f"refused: depth {args.depth} exceeds loop max_depth {loop_row['max_depth']}")
    p_err, parent_id = _sirke_parent(con, loop_row, args.parent)
    if p_err:
        return _fail(p_err)
    l_err, link_fields = _resolve_sirke_links(con, args)
    if l_err:
        return _fail(l_err)

    rid = store.new_id("R")
    author = args.author or scope.agent()
    findings = _multi_csv(getattr(args, "findings", None))
    evidence = _clean_items(getattr(args, "evidence", None))
    common = {
        "id": rid,
        "sirke_id": loop_row["id"],
        "parent_record_id": parent_id,
        "depth": args.depth,
        "author": author,
        "summary": args.summary,
        **link_fields,
    }
    if getattr(args, "assumption", None):
        common["assumption"] = args.assumption

    if action == "verdict":
        attempt_author = None
        if "attempt_id" in link_fields:
            att = con.execute("SELECT author FROM attempts WHERE id = ?",
                              (link_fields["attempt_id"],)).fetchone()
            attempt_author = att["author"] if att else None
        refusal = gate.sirke_verdict_refusal(author, evidence, attempt_author)
        if refusal:
            return _fail(f"refused: {refusal}")
        ev = _event(args, "sirke.verdict", **common, status=args.status,
                    findings=findings, evidence=evidence)
        _write(ev)
        if args.json:
            _print_json({"op": "sirke.verdict", "eid": ev["eid"], "id": rid,
                         "sirke_id": loop_row["id"], "status": args.status})
        else:
            print(rid)
        return 0

    if action == "spoke":
        try:
            axis = gate.normalize_axis(args.axis)
        except ValueError as err:
            return _fail(f"refused: {err}")
        siblings = [
            r[0] for r in con.execute(
                """SELECT axis FROM sirke_records
                   WHERE sirke_id = ? AND parent_record_id = ? AND depth = ?
                     AND kind = ? AND axis != ''""",
                (loop_row["id"], parent_id, args.depth, args.kind),
            ).fetchall()
        ]
        refusal = gate.sirke_axis_refusal(args.kind, args.depth, axis, siblings)
        if refusal:
            return _fail(f"refused: {refusal}")
        extra = {"kind": args.kind, "axis": axis, "status": args.status}
        if findings:
            extra["findings"] = findings
        if evidence:
            extra["evidence"] = evidence
        ev = _event(args, "sirke.spoke", **common, **extra)
        _write(ev)
        if args.json:
            _print_json({"op": "sirke.spoke", "eid": ev["eid"], "id": rid,
                         "sirke_id": loop_row["id"], "kind": args.kind,
                         "axis": axis, "axis_label": gate.axis_label(axis),
                         "status": args.status})
        else:
            print(rid)
        return 0

    if action == "compare":
        ev_err = gate.sirke_evidence_refusal(evidence)
        if ev_err:
            return _fail(f"refused: {ev_err}")
        s_err, scores = _parse_scores_json(args.scores)
        if s_err:
            return _fail(f"refused: {s_err}")
        sc_err = gate.sirke_scores_refusal(scores)
        if sc_err:
            return _fail(f"refused: {sc_err}")
        extra = {"status": args.status, "evidence": evidence, "scores": scores}
        if findings:
            extra["findings"] = findings
        ev = _event(args, "sirke.compare", **common, **extra)
        _write(ev)
        if args.json:
            _print_json({"op": "sirke.compare", "eid": ev["eid"], "id": rid,
                         "sirke_id": loop_row["id"], "status": args.status, "scores": scores})
        else:
            print(rid)
        return 0

    if action == "decide":
        ev_err = gate.sirke_evidence_refusal(evidence)
        if ev_err:
            return _fail(f"refused: {ev_err}")
        extra = {"status": args.status, "evidence": evidence}
        if args.winner:
            w_rec = con.execute("SELECT sirke_id FROM sirke_records WHERE id = ?",
                                (args.winner,)).fetchone()
            if w_rec is None or w_rec["sirke_id"] != loop_row["id"]:
                return _fail(f"no winner record {args.winner} in loop {loop_row['id']}")
            extra["winner_record_id"] = args.winner
        if args.scores is not None:
            s_err, scores = _parse_scores_json(args.scores)
            if s_err:
                return _fail(f"refused: {s_err}")
            extra["scores"] = scores
        if findings:
            extra["findings"] = findings
        ev = _event(args, "sirke.decide", **common, **extra)
        _write(ev)
        if args.json:
            _print_json({"op": "sirke.decide", "eid": ev["eid"], "id": rid,
                         "sirke_id": loop_row["id"], "status": args.status,
                         "winner_record_id": args.winner})
        else:
            print(rid)
        return 0

    if action == "escalate":
        ev_err = gate.sirke_evidence_refusal(evidence)
        if ev_err:
            return _fail(f"refused: {ev_err}")
        extra = {"status": args.status, "evidence": evidence}
        if args.best:
            b_rec = con.execute("SELECT sirke_id FROM sirke_records WHERE id = ?",
                                (args.best,)).fetchone()
            if b_rec is None or b_rec["sirke_id"] != loop_row["id"]:
                return _fail(f"no best record {args.best} in loop {loop_row['id']}")
            extra["best_record_id"] = args.best
        if findings:
            extra["findings"] = findings
        ev = _event(args, "sirke.escalate", **common, **extra)
        _write(ev)
        if args.json:
            _print_json({"op": "sirke.escalate", "eid": ev["eid"], "id": rid,
                         "sirke_id": loop_row["id"], "status": args.status,
                         "best_record_id": args.best})
        else:
            print(rid)
        return 0

    return _fail(f"unknown sirke action {action!r}")


def cmd_merge(args, con) -> int:
    if args.identical:
        rows = con.execute("""SELECT lower(trim(name)) AS n, group_concat(id, ' ') AS ids
            FROM records WHERE kind='problem' AND status='open'
            GROUP BY account, repo, n HAVING COUNT(*) > 1""").fetchall()
        for r in rows:
            print(f"{r['ids']}  {r['n'][:100]}")
        print(f"{len(rows)} groups with identical names. Merge with `kioku merge FROM INTO`.")
        return 0
    for ident in (args.source, args.into):
        row = _row(con, ident)
        if row is None or row["kind"] != "problem":
            return _fail(f"no problem {ident}")
    _write(_event(args, "problem.merge", **{"from": args.source, "into": args.into}))
    print(f"merged {args.source} into {args.into}")
    return 0


def cmd_rebuild(args, con) -> int:
    result = index.rebuild()
    print(f"events={result['events']} facts={result['facts']} problems={result['problems']} "
          f"attempts={result['attempts']} fact_links={result['fact_links']} "
          f"sirke_loops={result['sirke_loops']} sirke_records={result['sirke_records']} "
          f"broken={len(result['broken'])} anomalies={len(result['anomalies'])}")
    print(f"content_hash={result['hash']}")
    if args.check:
        for line in result["broken"]:
            print(f"BROKEN {line}")
        for line in result["anomalies"]:
            print(f"ANOMALY {line}")
    return 1 if args.check and (result["broken"] or result["anomalies"]) else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kioku", description="kioku: SIM problems and facts.")
    p.add_argument("--account", help="account scope, default: from accounts.json or 'personal'")
    p.add_argument("--repo", help="repo scope, default: git toplevel name, '*' outside git")
    p.add_argument("--actor", help="who writes the event, default: harness@host")
    p.add_argument("--all-scopes", action="store_true", help="ignore account and repo")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("read", help="print the index of open problems in scope")
    s.add_argument("--full", action="store_true", help="no 10,000 character cap")
    s = sub.add_parser("search", help="bm25 search over facts and problems")
    s.add_argument("query")
    s.add_argument("-n", "--limit", type=int, default=5)
    s.add_argument("--kind", choices=("fact", "problem"))
    s = sub.add_parser("brief", help="recall attempts by file or problem text")
    s.add_argument("--files", default="", help="comma list of files or directory prefixes")
    s.add_argument("--query", default="", help="free text for BM25 search")
    s.add_argument("--failed-only", action="store_true", help="only attempts with missed or failed checks")
    s.add_argument("-n", "--limit", type=int, default=5, help="maximum problems (default 5, cap 25)")
    s = sub.add_parser("show", help="show one record or attempt")
    s.add_argument("id")
    s = sub.add_parser("cite", help="cite a problem, or open one with --new")
    s.add_argument("id", nargs="?")
    s.add_argument("--new", metavar="NAME", help="open a new problem with this root cause")
    s.add_argument("--notes")
    s.add_argument("--note")
    s.add_argument("--domain")
    s = sub.add_parser("predict", help="add a pending attempt to a problem")
    s.add_argument("problem", nargs="?", help="problem ID or slug. A new slug opens a problem")
    s.add_argument("--new", metavar="NAME", help="name a new problem, optionally with a slug")
    s.add_argument("--what", required=True)
    s.add_argument("--files", default="")
    s.add_argument("--predicted", default="", help="comma list of checks expected to pass")
    s.add_argument("--axis", choices=(*"ABCDEF", ""), default="", help="Circle axis")
    s.add_argument("--assumption", default="", help="premise this attempt tests")
    s.add_argument("--author")
    s.add_argument("--round")
    s.add_argument("--sample")
    s.add_argument("--domain")
    s = sub.add_parser("observe", help="record the outcome of an attempt")
    s.add_argument("attempt")
    s.add_argument("--judge", required=True)
    s.add_argument("--evidence", required=True)
    s.add_argument("--fixed", default="")
    s.add_argument("--missed", default="")
    s.add_argument("--passed", type=int, default=0)
    s.add_argument("--total", type=int, default=0)
    sub.add_parser("pending", help="list attempts with no observed outcome")
    s = sub.add_parser("fact", help="add, list, retire, link, or unlink facts")
    fact_sub = s.add_subparsers(dest="action", required=True)
    fa = fact_sub.add_parser("add", help="add a fact")
    fa.add_argument("--type", choices=("user", "project", "reference"), required=True)
    fa.add_argument("--name", required=True)
    fa.add_argument("--description")
    fa.add_argument("--body", required=True)
    fa.add_argument("--json", action="store_true", help="emit JSON output")
    fl = fact_sub.add_parser("list", help="list active facts in scope")
    fl.add_argument("--json", action="store_true", help="emit JSON output")
    fr = fact_sub.add_parser("retire", help="retire a fact")
    fr.add_argument("id")
    fr.add_argument("--reason", required=True)
    fr.add_argument("--json", action="store_true", help="emit JSON output")
    fk = fact_sub.add_parser("link", help="link a fact or problem to another fact or problem")
    fk.add_argument("from_id")
    fk.add_argument("to_id")
    fk.add_argument("--type", choices=("relates_to", "supersedes", "contradicts", "belongs_to"),
                    required=True)
    fk.add_argument("--note")
    fk.add_argument("--weight", type=float)
    fk.add_argument("--json", action="store_true", help="emit JSON output")
    fu = fact_sub.add_parser("unlink", help="remove a typed link between facts or problems")
    fu.add_argument("from_id")
    fu.add_argument("to_id")
    fu.add_argument("--type", choices=("relates_to", "supersedes", "contradicts", "belongs_to"),
                    required=True)
    fu.add_argument("--reason")
    fu.add_argument("--json", action="store_true", help="emit JSON output")

    s = sub.add_parser("graph", help="export the scoped memory and Sirke graph")
    s.add_argument("--json", action="store_true", help="emit JSON graph payload")

    s = sub.add_parser("sirke", help="manage Sirke (Circle Rule) search loops and records")
    sirke_sub = s.add_subparsers(dest="sirke_action", required=True)

    so = sirke_sub.add_parser("open", help="open a new Sirke search loop")
    so.add_argument("--title", required=True)
    so.add_argument("--summary", required=True)
    so.add_argument("--slug")
    so.add_argument("--author")
    so.add_argument("--problem", help="optional SIM problem ID")
    so.add_argument("--attempt", help="optional SIM attempt ID")
    so.add_argument("--assumption", default="")
    so.add_argument("--findings", action="append", default=[])
    so.add_argument("--evidence", action="append", default=[])
    so.add_argument("--max-depth", type=int, choices=(0, 1, 2, 3), default=3)
    so.add_argument("--budget", type=int, default=6)
    so.add_argument("--json", action="store_true")

    sv = sirke_sub.add_parser("verdict", help="record a go/no-go verdict")
    sv.add_argument("sirke_id")
    sv.add_argument("--status", choices=("go", "no-go"), required=True)
    sv.add_argument("--depth", type=int, choices=(0, 1, 2, 3), required=True)
    sv.add_argument("--summary", required=True)
    sv.add_argument("--evidence", action="append", default=[])
    sv.add_argument("--findings", action="append", default=[])
    sv.add_argument("--parent")
    sv.add_argument("--author")
    sv.add_argument("--problem")
    sv.add_argument("--attempt")
    sv.add_argument("--assumption", default="")
    sv.add_argument("--json", action="store_true")

    ss = sirke_sub.add_parser("spoke", help="record a spoke, idea, turn, or postmortem")
    ss.add_argument("sirke_id")
    ss.add_argument("--depth", type=int, choices=(0, 1, 2, 3), required=True)
    ss.add_argument("--summary", required=True)
    ss.add_argument("--axis", default="", help="A..F or premise/approach/scope/tool/order/source_of_truth")
    ss.add_argument("--status", choices=("open", "running", "passed", "failed",
                                         "winner", "pruned", "merged-in", "parked"),
                    default="running")
    ss.add_argument("--kind", choices=("spoke", "idea", "turn", "postmortem"), default="spoke")
    ss.add_argument("--parent")
    ss.add_argument("--author")
    ss.add_argument("--assumption", default="")
    ss.add_argument("--findings", action="append", default=[])
    ss.add_argument("--evidence", action="append", default=[])
    ss.add_argument("--problem")
    ss.add_argument("--attempt")
    ss.add_argument("--json", action="store_true")

    sc = sirke_sub.add_parser("compare", help="record a comparison of candidate spokes")
    sc.add_argument("sirke_id")
    sc.add_argument("--depth", type=int, choices=(0, 1, 2, 3), required=True)
    sc.add_argument("--summary", required=True)
    sc.add_argument("--evidence", action="append", default=[])
    sc.add_argument("--scores", required=True, help="JSON object mapping spokes to score metrics")
    sc.add_argument("--status", choices=("open", "passed", "failed", "closed"), default="closed")
    sc.add_argument("--findings", action="append", default=[])
    sc.add_argument("--parent")
    sc.add_argument("--author")
    sc.add_argument("--problem")
    sc.add_argument("--attempt")
    sc.add_argument("--assumption", default="")
    sc.add_argument("--json", action="store_true")

    sd = sirke_sub.add_parser("decide", help="record a branch or loop decision")
    sd.add_argument("sirke_id")
    sd.add_argument("--depth", type=int, choices=(0, 1, 2, 3), required=True)
    sd.add_argument("--status", choices=("winner", "pruned", "merged-in", "parked", "closed", "go"),
                    required=True)
    sd.add_argument("--summary", required=True)
    sd.add_argument("--evidence", action="append", default=[])
    sd.add_argument("--winner", help="optional winning spoke record ID")
    sd.add_argument("--scores", help="optional JSON scores object")
    sd.add_argument("--findings", action="append", default=[])
    sd.add_argument("--parent")
    sd.add_argument("--author")
    sd.add_argument("--problem")
    sd.add_argument("--attempt")
    sd.add_argument("--assumption", default="")
    sd.add_argument("--json", action="store_true")

    se = sirke_sub.add_parser("escalate", help="escalate an exhausted or disproved Sirke loop")
    se.add_argument("sirke_id")
    se.add_argument("--depth", type=int, choices=(0, 1, 2, 3), required=True)
    se.add_argument("--summary", required=True)
    se.add_argument("--evidence", action="append", default=[])
    se.add_argument("--status", choices=("escalated", "parked"), default="escalated")
    se.add_argument("--best", help="optional best draft record ID")
    se.add_argument("--findings", action="append", default=[])
    se.add_argument("--parent")
    se.add_argument("--author")
    se.add_argument("--problem")
    se.add_argument("--attempt")
    se.add_argument("--assumption", default="")
    se.add_argument("--json", action="store_true")

    sh = sirke_sub.add_parser("show", help="show a Sirke loop and its record tree")
    sh.add_argument("id")
    sh.add_argument("--json", action="store_true")

    sl = sirke_sub.add_parser("list", help="list Sirke loops in scope")
    sl.add_argument("--status")
    sl.add_argument("--problem")
    sl.add_argument("-n", "--limit", type=int, default=50)
    sl.add_argument("--json", action="store_true")

    si = sirke_sub.add_parser("import-circle", help="idempotently import legacy Circle JSONL files")
    si.add_argument("records_dir")
    si.add_argument("--dry-run", action="store_true")
    si.add_argument("--json", action="store_true")

    s = sub.add_parser("merge", help="merge problem FROM into INTO, keep both histories")
    s.add_argument("source", nargs="?", metavar="FROM")
    s.add_argument("into", nargs="?", metavar="INTO")
    s.add_argument("--identical", action="store_true", help="list merge candidates")
    s = sub.add_parser("rebuild", help="rebuild the SQLite index from the event log")
    s.add_argument("--check", action="store_true", help="list broken lines and anomalies")
    return p


COMMANDS = {"read": cmd_read, "search": cmd_search, "show": cmd_show, "cite": cmd_cite,
            "predict": cmd_predict, "observe": cmd_observe, "pending": cmd_pending,
            "fact": cmd_fact, "graph": cmd_graph, "sirke": cmd_sirke,
            "merge": cmd_merge, "rebuild": cmd_rebuild}


def _check_args(args) -> str | None:
    if args.command == "fact" and args.action == "add" and not (args.type and args.name
                                                                 and args.body):
        return "fact add needs --type, --name and --body"
    if args.command == "fact" and args.action == "retire" and not (args.id and args.reason):
        return "fact retire needs an ID and --reason"
    if args.command == "merge" and not args.identical and not (args.source and args.into):
        return "merge needs FROM and INTO, or --identical"
    if args.command == "sirke" and args.sirke_action == "open" and args.budget < 1:
        return "sirke open needs --budget >= 1"
    return None


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.account is not None and not scope.valid_account(args.account):
        return _fail(f"invalid account {args.account!r}")
    args.account = args.account if args.account is not None else scope.account()
    args.repo = args.repo or scope.repo()
    problem = _check_args(args)
    if problem:
        return _fail(problem)
    try:
        if args.command == "brief":
            return cmd_brief(args)
        if args.command == "rebuild":
            return cmd_rebuild(args, None)
        con = index.open_index()
        try:
            return COMMANDS[args.command](args, con)
        finally:
            con.close()
    except schema.SchemaError as error:
        return _fail(f"refused: event does not match its schema: {error}")

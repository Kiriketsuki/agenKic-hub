"""kioku: command line front end for the kioku store."""

import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing

from . import gate, index, report, schema, scope, store

USAGE_EXIT = 2


def _csv(text: str | None) -> list[str]:
    return [x.strip() for x in (text or "").split(",") if x.strip()]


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
    return re.fullmatch(r"[a-z0-9][a-z0-9-]*\.[AEFP]-[0-9a-z]+", ident, re.I | re.ASCII) is not None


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
        if attempt is None:
            return _fail(f"no record {args.id}")
        print(json.dumps(_attempt_dict(attempt), indent=2, ensure_ascii=False))
        return 0
    out = {k: row[k] for k in row.keys() if k != "extra"} | json.loads(row["extra"])
    if row["kind"] == "problem":
        rows = con.execute("SELECT * FROM attempts WHERE problem = ? ORDER BY created",
                           (row["id"],)).fetchall()
        out["attempts"] = [_attempt_dict(a) for a in rows]
        out["aliases"] = [a[0] for a in con.execute(
            "SELECT alias FROM aliases WHERE target = ?", (row["id"],))]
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
        _write(_event(args, "fact.put", id=fid, type=args.type, name=args.name,
                      description=args.description or "", body=args.body))
        print(fid)
    elif args.action == "retire":
        row = _row(con, args.id)
        if row is None or row["kind"] != "fact":
            return _fail(f"no fact {args.id}. Run `kioku fact list` to see fact IDs.")
        _write(_event(args, "fact.retire", id=args.id, reason=args.reason))
        print(f"retired {args.id}")
    else:
        where, params = report.scope_clause(args.account, args.repo, args.all_scopes)
        for r in con.execute(f"SELECT * FROM records WHERE kind='fact' AND status='active' "
                             f"AND {where} ORDER BY updated DESC", params):
            print(f"{r['id']}  {r['type']}  [{r['repo']}] {r['name']}: {r['description'][:100]}")
    return 0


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
          f"attempts={result['attempts']} broken={len(result['broken'])} "
          f"anomalies={len(result['anomalies'])}")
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
    s = sub.add_parser("fact", help="add, list or retire a fact")
    s.add_argument("action", choices=("add", "list", "retire"))
    s.add_argument("id", nargs="?")
    s.add_argument("--type", choices=("user", "project", "reference"))
    s.add_argument("--name")
    s.add_argument("--description")
    s.add_argument("--body")
    s.add_argument("--reason")
    s = sub.add_parser("merge", help="merge problem FROM into INTO, keep both histories")
    s.add_argument("source", nargs="?", metavar="FROM")
    s.add_argument("into", nargs="?", metavar="INTO")
    s.add_argument("--identical", action="store_true", help="list merge candidates")
    s = sub.add_parser("rebuild", help="rebuild the SQLite index from the event log")
    s.add_argument("--check", action="store_true", help="list broken lines and anomalies")
    return p


COMMANDS = {"read": cmd_read, "search": cmd_search, "show": cmd_show, "cite": cmd_cite,
            "predict": cmd_predict, "observe": cmd_observe, "pending": cmd_pending,
            "fact": cmd_fact, "merge": cmd_merge, "rebuild": cmd_rebuild}


def _check_args(args) -> str | None:
    if args.command == "fact" and args.action == "add" and not (args.type and args.name
                                                                 and args.body):
        return "fact add needs --type, --name and --body"
    if args.command == "fact" and args.action == "retire" and not (args.id and args.reason):
        return "fact retire needs an ID and --reason"
    if args.command == "merge" and not args.identical and not (args.source and args.into):
        return "merge needs FROM and INTO, or --identical"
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

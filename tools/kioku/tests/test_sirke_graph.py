"""Tests for Fact graph links, Sirke lifecycle & invariants, graph JSON, and Circle import."""

import json
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest

from helpers import attempt, ev, fact, problem
from kioku import cli, gate, index, sirke, store

SCOPE = ["--account", "personal", "--repo", "demo"]


def run(*argv: str) -> int:
    return cli.main([*SCOPE, *argv])


def run_json(capsys: pytest.CaptureFixture, *argv: str) -> dict:
    assert run(*argv, "--json") == 0
    captured = capsys.readouterr()
    assert not captured.err
    return json.loads(captured.out)


# ---------------------------------------------------------------- Fact links

def test_fact_link_unlink_lifecycle_and_incremental_parity(root: Path, capsys):
    f1 = run_json(capsys, "fact", "add", "--type", "project", "--name", "Lock rule",
                  "--description", "Use single writer", "--body", "Serialize appends")["id"]
    f2 = run_json(capsys, "fact", "add", "--type", "reference", "--name", "Old lock rule",
                  "--body", "Legacy note")["id"]
    assert run("cite", "--new", "lock timeout") == 0
    pid = capsys.readouterr().out.strip()

    linked = run_json(capsys, "fact", "link", f1, f2, "--type", "supersedes",
                      "--note", "replaces old rule", "--weight", "0.9")
    assert linked["from_id"] == f1 and linked["to_id"] == f2 and linked["weight"] == 0.9
    run_json(capsys, "fact", "link", f1, pid, "--type", "relates_to", "--note", "mitigates")
    assert index.update(root) == "incremental"

    # Re-linking updates note/weight idempotently.
    run_json(capsys, "fact", "link", f1, f2, "--type", "supersedes",
             "--note", "updated note", "--weight", "0.5")
    assert index.update(root) == "incremental"

    # Show includes links.
    assert run("show", f1) == 0
    shown = json.loads(capsys.readouterr().out)
    assert len(shown["links"]) == 2
    sup = [lk for lk in shown["links"] if lk["edge_type"] == "supersedes"][0]
    assert sup["note"] == "updated note" and sup["weight"] == 0.5

    # Self-link and missing targets are refused without writing.
    assert run("fact", "link", f1, f1, "--type", "contradicts") == 2
    assert "cannot link" in capsys.readouterr().err
    assert run("fact", "link", f1, store.new_id("F"), "--type", "belongs_to") == 2
    assert "no fact or problem" in capsys.readouterr().err

    # Unlink removes the edge in incremental mode and matches full rebuild.
    unlinked = run_json(capsys, "fact", "unlink", f1, f2, "--type", "supersedes",
                        "--reason", "cleanup")
    assert unlinked["op"] == "fact.unlink"
    assert index.update(root) == "incremental"

    # Unlinking again fails cleanly.
    assert run("fact", "unlink", f1, f2, "--type", "supersedes") == 2
    assert "no link" in capsys.readouterr().err

    with closing(index.connect(root)) as con:
        inc_hash = index.content_hash(con)
        remaining = con.execute("SELECT from_id, to_id, edge_type FROM fact_links").fetchall()
    assert [(r[0], r[1], r[2]) for r in remaining] == [(f1, pid, "relates_to")]
    rebuilt = index.rebuild(root)
    assert rebuilt["hash"] == inc_hash and rebuilt["fact_links"] == 1
    assert rebuilt["anomalies"] == [] and rebuilt["broken"] == []


def test_fact_link_unlink_relink_same_batch_and_clock_skew(root: Path):
    f1, f2 = fact("first"), fact("second")
    lk = ev("fact.link", from_id=f1["id"], to_id=f2["id"], edge_type="contradicts", weight=0.4)
    # Force clock skew: link arrives with earlier timestamp than facts.
    lk["ts"] = "2020-01-01T00:00:00.000000Z"
    f1["ts"] = "2020-01-02T00:00:00.000000Z"
    f2["ts"] = "2020-01-03T00:00:00.000000Z"
    store.append([lk, f1, f2], root)
    assert index.update(root) == "full"

    # Unlink then re-link in one incremental batch.
    unlk = ev("fact.unlink", from_id=f1["id"], to_id=f2["id"], edge_type="contradicts")
    relk = ev("fact.link", from_id=f1["id"], to_id=f2["id"], edge_type="contradicts",
              note="restored", weight=2.0)
    store.append([unlk, relk], root)
    assert index.update(root) == "incremental"
    with closing(index.connect(root)) as con:
        inc_hash = index.content_hash(con)
        row = con.execute("SELECT note, weight FROM fact_links").fetchone()
    assert (row["note"], row["weight"]) == ("restored", 2.0)
    assert index.rebuild(root)["hash"] == inc_hash


def test_problem_merge_rekeys_fact_links_and_sirke_problem_refs(root: Path):
    f = fact("context")
    p1, p2 = problem("dup"), problem("canon")
    sid = store.new_id("S")
    lk_fp = ev("fact.link", from_id=f["id"], to_id=p1["id"], edge_type="belongs_to")
    lk_pp = ev("fact.link", from_id=p1["id"], to_id=p2["id"], edge_type="relates_to")
    so = ev("sirke.open", sirke_id=sid, title="Loop", author="orch@a", summary="Start",
            problem_id=p1["id"])
    merge = ev("problem.merge", **{"from": p1["id"], "into": p2["id"]})
    store.append([f, p1, p2, lk_fp, lk_pp, so, merge], root)
    rebuilt = index.rebuild(root)
    assert rebuilt["anomalies"] == [] and rebuilt["fact_links"] == 1
    with closing(index.connect(root)) as con:
        link = con.execute("SELECT from_id, to_id, edge_type FROM fact_links").fetchone()
        loop = con.execute("SELECT problem_id FROM sirke_loops WHERE id = ?", (sid,)).fetchone()
    assert (link["from_id"], link["to_id"], link["edge_type"]) == (f["id"], p2["id"], "belongs_to")
    assert loop["problem_id"] == p2["id"]


# ---------------------------------------------------------------- Sirke lifecycle & invariants

def test_sirke_full_lifecycle_cli_and_tree(root: Path, capsys):
    assert run("cite", "--new", "worker timeout") == 0
    pid = capsys.readouterr().out.strip()
    assert run("predict", pid, "--what", "retry lock", "--author", "builder@a") == 0
    aid = capsys.readouterr().out.strip()

    opened = run_json(capsys, "sirke", "open", "--title", "Fix worker timeout",
                      "--summary", "Start Spoke 0", "--slug", "worker-timeout",
                      "--problem", pid, "--attempt", aid, "--author", "orch@a")
    sid = opened["sirke_id"]

    # Spoke 0 at depth 0 (axis optional).
    sp0 = run_json(capsys, "sirke", "spoke", sid, "--depth", "0", "--summary", "Initial patch",
                   "--author", "builder@a", "--attempt", aid)["id"]

    # Verdict by independent judge (no-go).
    v1 = run_json(capsys, "sirke", "verdict", sid, "--parent", sp0, "--status", "no-go",
                  "--depth", "0", "--summary", "F1 still fails under load",
                  "--findings", "F1,F2", "--evidence", "pytest: 1 failed, 5 passed",
                  "--author", "reviewer@b", "--attempt", aid,
                  "--assumption", "single queue handles bursts")["id"]

    # Launch 3-wide orthogonal beam at depth 1 (mix letters and full names).
    sp_a = run_json(capsys, "sirke", "spoke", sid, "--parent", v1, "--depth", "1",
                    "--axis", "premise", "--summary", "Re-examine burst source",
                    "--assumption", "queue is not the bottleneck", "--author", "w1@a")["id"]
    sp_b = run_json(capsys, "sirke", "spoke", sid, "--parent", v1, "--depth", "1",
                    "--axis", "B", "--summary", "Split read/write locks",
                    "--assumption", "lock contention causes timeout", "--author", "w2@a")["id"]
    sp_f = run_json(capsys, "sirke", "spoke", sid, "--parent", v1, "--depth", "1",
                    "--axis", "source_of_truth", "--summary", "Read WAL directly",
                    "--assumption", "stale cache causes retries", "--author", "w3@a")["id"]

    # Compare spokes on fixed verification check.
    scores = json.dumps({
        sp_a: {"failing_checks": 1, "open_findings": 1, "diff_lines": 10},
        sp_b: {"failing_checks": 0, "open_findings": 0, "diff_lines": 24},
        sp_f: {"failing_checks": 1, "open_findings": 2, "diff_lines": 40},
    })
    cmp_id = run_json(capsys, "sirke", "compare", sid, "--parent", v1, "--depth", "1",
                      "--summary", "Spoke B passes all checks",
                      "--evidence", "pytest-beam-run", "--findings", "F1,F2",
                      "--scores", scores, "--author", "orch@a")["id"]

    # Decide winner.
    dec = run_json(capsys, "sirke", "decide", sid, "--parent", cmp_id, "--depth", "1",
                   "--status", "winner", "--winner", sp_b,
                   "--summary", "Ship Spoke B", "--evidence", "ci-green", "--author", "orch@a")
    assert dec["winner_record_id"] == sp_b

    # Show by slug and inspect nested tree.
    shown = run_json(capsys, "sirke", "show", "worker-timeout")
    assert shown["loop"]["status"] == "winner"
    assert shown["loop"]["winner_record_id"] == sp_b
    assert shown["loop"]["spoke_count"] == 4
    assert shown["loop"]["record_count"] == 8
    assert shown["loop"]["max_depth_seen"] == 1
    tree = shown["tree"]
    assert tree["id"] == sid and len(tree["children"]) == 1
    sp0_node = tree["children"][0]
    v1_node = sp0_node["children"][0]
    assert len(v1_node["children"]) == 4  # 3 spokes + 1 compare
    spoke_axes = sorted((c["axis"], c["axis_label"]) for c in v1_node["children"] if c["kind"] == "spoke")
    assert spoke_axes == [("A", "premise"), ("B", "approach"), ("F", "source_of_truth")]

    # List filter by status & problem.
    listed = run_json(capsys, "sirke", "list", "--status", "winner", "--problem", pid)
    assert [lp["id"] for lp in listed["loops"]] == [sid]

    # Incremental hash equals full rebuild with 0 anomalies.
    with closing(index.open_index(root)) as con:
        inc_hash = index.content_hash(con)
    rebuilt = index.rebuild(root)
    assert rebuilt["hash"] == inc_hash
    assert rebuilt["sirke_loops"] == 1 and rebuilt["sirke_records"] == 8
    assert rebuilt["anomalies"] == [] and rebuilt["broken"] == []


def test_sirke_axis_collision_depth_and_judge_invariants(root: Path, capsys):
    p = problem("race")
    a = attempt(p["id"], author="builder@host1")
    store.append([p, a], root)

    sid = run_json(capsys, "sirke", "open", "--title", "Race loop", "--summary", "Open",
                   "--max-depth", "1", "--author", "orch@a")["sirke_id"]
    vid = run_json(capsys, "sirke", "verdict", sid, "--status", "no-go", "--depth", "0",
                   "--summary", "Failed", "--evidence", "log1", "--author", "reviewer@b")["id"]

    # Missing axis at depth >= 1 is rejected.
    assert run("sirke", "spoke", sid, "--parent", vid, "--depth", "1",
               "--summary", "No axis") == 2
    assert "requires an axis" in capsys.readouterr().err

    # First axis B succeeds; duplicate axis B under same parent/depth fails in CLI.
    assert run("sirke", "spoke", sid, "--parent", vid, "--depth", "1", "--axis", "B",
               "--summary", "Approach 1") == 0
    capsys.readouterr()
    assert run("sirke", "spoke", sid, "--parent", vid, "--depth", "1", "--axis", "approach",
               "--summary", "Approach 2") == 2
    assert "already used" in capsys.readouterr().err

    # Depth exceeding loop max_depth is rejected.
    assert run("sirke", "spoke", sid, "--parent", vid, "--depth", "2", "--axis", "C",
               "--summary", "Too deep") == 2
    assert "max_depth" in capsys.readouterr().err

    # Verdict linked to SIM attempt refuses same author (including invisible-char bypass).
    for bad_judge in ("builder@host2", "BUILDER", "buil\u200bder@x"):
        assert run("sirke", "verdict", sid, "--status", "go", "--depth", "0",
                   "--summary", "Self ok", "--evidence", "log",
                   "--attempt", a["id"], "--author", bad_judge) == 2
        assert "is the author" in capsys.readouterr().err

    # Verdict/compare/decide/escalate refuse empty or invisible evidence.
    assert run("sirke", "verdict", sid, "--status", "go", "--depth", "0",
               "--summary", "No ev", "--author", "reviewer@b") == 2
    assert "evidence" in capsys.readouterr().err
    assert run("sirke", "verdict", sid, "--status", "go", "--depth", "0",
               "--summary", "Invis ev", "--evidence", "\u200b", "--author", "reviewer@b") == 2
    assert "evidence" in capsys.readouterr().err
    assert run("sirke", "compare", sid, "--depth", "1", "--summary", "Empty scores",
               "--evidence", "log", "--scores", "{}") == 2
    assert "scores" in capsys.readouterr().err

    # Direct append bypassing CLI is still caught by fold gate and flagged as anomalies.
    dup_ev = ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid, parent_record_id=vid,
                depth=1, axis="B", status="running", author="rogue@x", summary="dup axis")
    self_v = ev("sirke.verdict", id=store.new_id("R"), sirke_id=sid, parent_record_id=sid,
                status="go", depth=0, author="builder@other", summary="self",
                findings=[], evidence=["log"], attempt_id=a["id"])
    deep_ev = ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid, parent_record_id=vid,
                 depth=2, axis="C", status="running", author="rogue@x", summary="deep")
    store.append([dup_ev, self_v, deep_ev], root)
    assert index.update(root) == "incremental"
    with closing(index.connect(root)) as con:
        inc_hash = index.content_hash(con)
    rebuilt = index.rebuild(root)
    assert rebuilt["hash"] == inc_hash
    assert len(rebuilt["anomalies"]) == 3
    assert any("already used" in x for x in rebuilt["anomalies"])
    assert any("is the author" in x for x in rebuilt["anomalies"])
    assert any("max_depth" in x for x in rebuilt["anomalies"])


def test_sirke_escalate_and_out_of_order_replay(root: Path, capsys):
    sid = store.new_id("S")
    sp_id = store.new_id("R")
    esc_id = store.new_id("R")
    e_open = ev("sirke.open", sirke_id=sid, title="Hard bug", author="orch@a", summary="Start")
    e_spoke = ev("sirke.spoke", id=sp_id, sirke_id=sid, parent_record_id=sid, depth=0,
                 axis="A", status="failed", author="w@a", summary="Draft")
    e_esc = ev("sirke.escalate", id=esc_id, sirke_id=sid, parent_record_id=sp_id, depth=1,
               status="escalated", author="orch@a", summary="Exhausted budget",
               evidence=["postmortem-all"], best_record_id=sp_id)
    # Reverse timestamps so escalation sorts before spoke and open (clock skew).
    e_esc["ts"] = "2020-01-01T00:00:00.000000Z"
    e_spoke["ts"] = "2020-01-02T00:00:00.000000Z"
    e_open["ts"] = "2020-01-03T00:00:00.000000Z"
    store.append([e_esc, e_spoke, e_open], root)
    rebuilt = index.rebuild(root)
    assert rebuilt["anomalies"] == [] and rebuilt["broken"] == []
    shown = run_json(capsys, "sirke", "show", sid)
    assert shown["loop"]["status"] == "escalated"
    assert shown["loop"]["best_record_id"] == sp_id


# ---------------------------------------------------------------- Graph JSON & scope

def test_graph_json_exact_contract_and_scope_filtering(root: Path, capsys):
    f_demo = fact("demo fact")
    f_global = dict(fact("global fact"), repo="*")
    f_other_repo = dict(fact("other repo fact"), repo="other-repo")
    f_work = dict(fact("work fact"), account="work")
    p_demo = problem("demo problem")
    p_merged = problem("merged stub")
    a_demo = attempt(p_demo["id"])
    a_other = dict(attempt(p_demo["id"]), repo="other-repo")
    lk_demo = ev("fact.link", from_id=f_demo["id"], to_id=p_demo["id"], edge_type="relates_to")
    lk_work = dict(ev("fact.link", from_id=f_work["id"], to_id=f_work["id"], edge_type="relates_to"),
                   account="work")  # self-link ignored as anomaly; add valid work link below
    f_work2 = dict(fact("work fact 2"), account="work")
    lk_work_valid = dict(ev("fact.link", from_id=f_work["id"], to_id=f_work2["id"],
                            edge_type="supersedes"), account="work")
    sid_demo = store.new_id("S")
    sid_work = store.new_id("S")
    so_demo = ev("sirke.open", sirke_id=sid_demo, title="Demo loop", author="orch@a", summary="Start")
    sp_demo = ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid_demo, parent_record_id=sid_demo,
                 depth=1, axis="C", status="running", author="w@a", summary="Scope cut")
    so_work = dict(ev("sirke.open", sirke_id=sid_work, title="Work loop", author="orch@a",
                      summary="Work"), account="work")
    merge = ev("problem.merge", **{"from": p_merged["id"], "into": p_demo["id"]})

    store.append([
        f_demo, f_global, f_other_repo, f_work, f_work2,
        p_demo, p_merged, a_demo, a_other, lk_demo, lk_work_valid,
        so_demo, sp_demo, so_work, merge,
    ], root)

    scoped = run_json(capsys, "graph")
    assert set(scoped.keys()) == {
        "schemaVersion", "scope", "facts", "problems", "attempts",
        "factLinks", "sirkeLoops", "sirkeRecords",
    }
    assert scoped["schemaVersion"] == 1
    assert scoped["scope"] == {"account": "personal", "repo": "demo", "allScopes": False}
    assert {x["id"] for x in scoped["facts"]} == {f_demo["id"], f_global["id"]}
    assert [x["id"] for x in scoped["problems"]] == [p_demo["id"]]
    assert scoped["problems"][0]["aliases"] == [p_merged["id"]]
    assert [x["id"] for x in scoped["attempts"]] == [a_demo["id"]]
    assert len(scoped["factLinks"]) == 1 and scoped["factLinks"][0]["from_id"] == f_demo["id"]
    assert [x["id"] for x in scoped["sirkeLoops"]] == [sid_demo]
    assert len(scoped["sirkeRecords"]) == 2
    spoke_rec = [r for r in scoped["sirkeRecords"] if r["kind"] == "spoke"][0]
    assert spoke_rec["axis"] == "C" and spoke_rec["axis_label"] == "scope"

    # --all-scopes includes every account and repo.
    assert cli.main(["--all-scopes", "graph", "--json"]) == 0
    all_graph = json.loads(capsys.readouterr().out)
    assert all_graph["scope"]["allScopes"] is True
    assert len(all_graph["facts"]) == 5
    assert len(all_graph["factLinks"]) == 2
    assert len(all_graph["sirkeLoops"]) == 2
    assert len(all_graph["sirkeRecords"]) == 3


# ---------------------------------------------------------------- Legacy Circle import

def _write_legacy_circle(records_dir: Path) -> Path:
    records_dir.mkdir(parents=True, exist_ok=True)
    cid = "c-20261215-demo-lock-fix"
    lines = [
        {
            "id": f"{cid}/c0", "circle": cid, "parent": None, "kind": "circle",
            "depth": 0, "axis": None, "status": "open",
            "at": "2026-12-15T10:00:00+08:00", "author": "orch@dev",
            "summary": "Fix lock contention in demo", "findings": [], "evidence": ["issue#12"],
            "assumption": None, "scores": None,
        },
        {
            "id": f"{cid}/v1", "circle": cid, "parent": f"{cid}/c0", "kind": "verdict",
            "depth": 0, "axis": None, "status": "no-go",
            "at": "2026-12-15T10:15:00+08:00", "author": "reviewer@dev",
            "summary": "F1 race remains", "findings": ["F1"], "evidence": ["ci#44"],
            "assumption": "single lock works", "scores": None,
        },
        {
            "id": f"{cid}/i1", "circle": cid, "parent": f"{cid}/v1", "kind": "idea",
            "depth": 1, "axis": "A premise", "status": "open",
            "at": "2026-12-15T10:20:00+08:00", "author": "orch@dev",
            "summary": "Question lock need", "findings": [], "evidence": [],
            "assumption": "writes actually overlap", "scores": None,
        },
        {
            "id": f"{cid}/s1", "circle": cid, "parent": f"{cid}/i1", "kind": "spoke",
            "depth": 1, "axis": "A premise", "status": "failed",
            "at": "2026-12-15T10:25:00+08:00", "author": "worker1@dev",
            "summary": "Lock-free attempt failed", "findings": ["F1"], "evidence": ["commit1"],
            "assumption": "writes overlap", "scores": None,
        },
        {
            "id": f"{cid}/p1", "circle": cid, "parent": f"{cid}/s1", "kind": "postmortem",
            "depth": 1, "axis": None, "status": "pruned",
            "at": "2026-12-15T10:30:00+08:00", "author": "worker1@dev",
            "summary": "Concurrent writers corrupt tail", "findings": [], "evidence": ["log1"],
            "assumption": "lock-free append is atomic", "scores": None,
        },
        {
            "id": f"{cid}/i2", "circle": cid, "parent": f"{cid}/v1", "kind": "idea",
            "depth": 1, "axis": "B approach", "status": "open",
            "at": "2026-12-15T10:20:00+08:00", "author": "orch@dev",
            "summary": "Two-phase lock", "findings": [], "evidence": [],
            "assumption": "coarse lock starves readers", "scores": None,
        },
        {
            "id": f"{cid}/s2", "circle": cid, "parent": f"{cid}/i2", "kind": "spoke",
            "depth": 1, "axis": "B approach", "status": "passed",
            "at": "2026-12-15T10:35:00+08:00", "author": "worker2@dev",
            "summary": "Split index and store locks", "findings": [], "evidence": ["commit2"],
            "assumption": "coarse lock starves readers", "scores": None,
        },
        {
            "id": f"{cid}/cmp1", "circle": cid, "parent": f"{cid}/v1", "kind": "comparison",
            "depth": 1, "axis": None, "status": "closed",
            "at": "2026-12-15T10:40:00+08:00", "author": "orch@dev",
            "summary": "s2 passes all checks", "findings": ["F1"], "evidence": ["ci#45"],
            "assumption": None, "scores": {"s1": {"failing": 1}, "s2": {"failing": 0}},
        },
        {
            "id": f"{cid}/d1", "circle": cid, "parent": f"{cid}/cmp1", "kind": "decision",
            "depth": 1, "axis": None, "status": "winner",
            "at": "2026-12-15T10:45:00+08:00", "author": "orch@dev",
            "summary": "Merge s2", "findings": [], "evidence": ["pr#99"],
            "assumption": None, "scores": None,
        },
    ]
    path = records_dir / f"{cid}.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def test_import_circle_idempotent_and_cross_clone_mergeable(root: Path, tmp_path: Path, capsys):
    legacy_root = tmp_path / "circle"
    _write_legacy_circle(legacy_root / "records")

    # Dry run writes nothing.
    dry = run_json(capsys, "sirke", "import-circle", str(legacy_root), "--dry-run")
    assert dry["files"] == 1 and dry["eventsReady"] == 9 and dry["eventsWritten"] == 0
    assert not (root / "events.jsonl").exists()

    # First real import writes all 9 events cleanly.
    first = run_json(capsys, "sirke", "import-circle", str(legacy_root))
    assert first["eventsWritten"] == 9 and first["skippedExisting"] == 0 and first["warnings"] == []
    rebuilt = index.rebuild(root)
    assert rebuilt["broken"] == [] and rebuilt["anomalies"] == []
    assert rebuilt["sirke_loops"] == 1 and rebuilt["sirke_records"] == 9

    # Show works by legacy slug!
    shown = run_json(capsys, "sirke", "show", "c-20261215-demo-lock-fix")
    assert shown["loop"]["status"] == "winner"
    assert shown["loop"]["spoke_count"] == 2
    assert len(shown["records"]) == 9

    # Second import is 100% idempotent (0 writes, 9 skipped).
    second = run_json(capsys, "sirke", "import-circle", str(legacy_root))
    assert second["eventsWritten"] == 0 and second["skippedExisting"] == 9

    # Independent import into a second store produces identical content_hash, and union-merged
    # concatenation deduplicates cleanly!
    root2 = tmp_path / "store2"
    root2.mkdir()
    res2 = sirke.import_circle(legacy_root, account="personal", repo="demo",
                               actor="other@host2", root=root2)
    assert res2["eventsWritten"] == 9
    merged_root = tmp_path / "merged"
    merged_root.mkdir()
    (merged_root / "events.jsonl").write_bytes(
        (root / "events.jsonl").read_bytes() + (root2 / "events.jsonl").read_bytes()
    )
    merged_res = index.rebuild(merged_root)
    assert merged_res["hash"] == rebuilt["hash"]
    assert merged_res["events"] == 9 and merged_res["anomalies"] == []


def test_v4_to_v5_upgrade_preserves_existing_events(root: Path):
    p = problem("existing v4 problem")
    f = fact("existing v4 fact")
    store.append([p, f], root)
    with closing(sqlite3.connect(index.db_path(root))) as con:
        con.executescript("""
            CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO meta VALUES ('version', '4');
            CREATE TABLE attempts_fts(what);
        """)
    with closing(index.open_index(root)) as con:
        assert dict(con.execute("SELECT * FROM meta"))["version"] == index.STATE_VERSION
        assert con.execute("SELECT COUNT(*) FROM fact_links").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM sirke_loops").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 2
    assert index.update(root) == "fresh"


def test_import_circle_edge_cases_and_plain_text_cli(root: Path, tmp_path: Path, capsys):
    rec_dir = tmp_path / "edge-records"
    rec_dir.mkdir()
    cid = "c-20261216-demo-edge"
    # No root circle line, duplicate axis on second spoke, escalation, and one bad JSON line.
    lines = [
        json.dumps({
            "id": f"{cid}/v1", "circle": cid, "parent": None, "kind": "verdict",
            "depth": 0, "axis": None, "status": "no-go", "at": "2026-12-16T01:00:00Z",
            "author": "rev@a", "summary": "Initial fail", "findings": ["F1"], "evidence": [],
        }),
        json.dumps({
            "id": f"{cid}/s1", "circle": cid, "parent": f"{cid}/v1", "kind": "spoke",
            "depth": 1, "axis": "D tool or model", "status": "failed",
            "at": "2026-12-16T01:05:00Z", "author": "w1@a", "summary": "Spoke D",
        }),
        json.dumps({
            "id": f"{cid}/s2", "circle": cid, "parent": f"{cid}/v1", "kind": "spoke",
            "depth": 1, "axis": "D tool or model", "status": "failed",
            "at": "2026-12-16T01:06:00Z", "author": "w2@a", "summary": "Duplicate D",
        }),
        json.dumps({
            "id": f"{cid}/e1", "circle": cid, "parent": f"{cid}/s1", "kind": "escalation",
            "depth": 1, "axis": None, "status": "escalated",
            "at": "2026-12-16T01:10:00Z", "author": "orch@a", "summary": "Need user",
        }),
        "{broken json line",
    ]
    (rec_dir / f"{cid}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    res = run_json(capsys, "sirke", "import-circle", str(rec_dir))
    assert res["eventsWritten"] == 5  # synthetic open + 4 valid records
    assert len(res["warnings"]) == 2  # broken JSON + duplicate axis downgrade
    assert run("rebuild", "--check") == 0
    rebuild_out = capsys.readouterr().out
    assert "sirke_loops=1 sirke_records=5" in rebuild_out

    # Plain-text CLI outputs work cleanly.
    assert run("sirke", "list") == 0
    assert cid in capsys.readouterr().out
    assert run("sirke", "show", cid) == 0
    show_txt = capsys.readouterr().out
    assert "[escalated]" in show_txt and "[D tool]" in show_txt
    assert run("graph") == 0
    assert "sirke_loops=1 sirke_records=5" in capsys.readouterr().out

    # `kioku show <loop-id>` and `kioku show <record-id>` work too.
    loop_json = run_json(capsys, "sirke", "show", cid)
    assert run("show", loop_json["loop"]["id"]) == 0
    assert json.loads(capsys.readouterr().out)["loop"]["id"] == loop_json["loop"]["id"]
    child_id = loop_json["records"][1]["id"]
    assert run("show", child_id) == 0
    assert json.loads(capsys.readouterr().out)["id"] == child_id


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True).stdout


def test_union_merge_with_fact_links_and_sirke_converges(tmp_path: Path):
    base = tmp_path / "base"
    base.mkdir()
    _git(base, "init", "-q", "-b", "main")
    (base / ".gitattributes").write_text("events*.jsonl merge=union\n")
    (base / ".gitignore").write_text("kioku.db\nkioku.db-*\n.kioku.lock\n")
    f1, f2 = fact("shared-1"), fact("shared-2")
    sid = store.new_id("S")
    so = ev("sirke.open", sirke_id=sid, title="Shared loop", author="orch@a", summary="Base")
    vid = store.new_id("R")
    v1 = ev("sirke.verdict", id=vid, sirke_id=sid, parent_record_id=sid, status="no-go",
            depth=0, author="rev@a", summary="Need beam", findings=["F1"], evidence=["ci-0"])
    store.append([f1, f2, so, v1], base)
    _git(base, "add", "-A")
    _git(base, "commit", "-q", "-m", "base")

    a, b = tmp_path / "a", tmp_path / "b"
    shutil.copytree(base, a)
    shutil.copytree(base, b)

    # Clone A links f1 -> f2 and adds axis A spoke.
    store.append([
        ev("fact.link", from_id=f1["id"], to_id=f2["id"], edge_type="relates_to", note="from a"),
        ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid, parent_record_id=vid,
           depth=1, axis="A", status="running", author="w1@a", summary="Spoke A"),
    ], a)
    _git(a, "commit", "-q", "-am", "clone a")

    # Clone B links f2 -> f1 and adds axis B spoke.
    store.append([
        ev("fact.link", from_id=f2["id"], to_id=f1["id"], edge_type="supersedes", note="from b"),
        ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid, parent_record_id=vid,
           depth=1, axis="B", status="passed", author="w2@b", summary="Spoke B"),
    ], b)
    _git(b, "commit", "-q", "-am", "clone b")

    a2, b2 = tmp_path / "a2", tmp_path / "b2"
    shutil.copytree(a, a2)
    shutil.copytree(b, b2)
    _git(a2, "pull", "-q", "--no-rebase", "--no-edit", str(b), "main")
    _git(b2, "pull", "-q", "--no-rebase", "--no-edit", str(a), "main")

    ra, rb = index.rebuild(a2), index.rebuild(b2)
    assert ra["hash"] == rb["hash"]
    assert ra["broken"] == [] and ra["anomalies"] == []
    assert ra["fact_links"] == 2 and ra["sirke_loops"] == 1 and ra["sirke_records"] == 4


def test_review_edge_cases_pruned_status_empty_body_and_cross_loop(root: Path, capsys):
    # 1. Empty --body on `fact add` is refused cleanly (exit 2).
    assert run("fact", "add", "--type", "project", "--name", "empty", "--body", "") == 2
    assert "fact add needs --type, --name and --body" in capsys.readouterr().err

    # 2. `sirke.decide --status pruned` must NOT clobber running or winner loop status.
    sid1 = run_json(capsys, "sirke", "open", "--title", "Loop 1", "--summary", "Open",
                    "--author", "orch@a")["sirke_id"]
    sid2 = run_json(capsys, "sirke", "open", "--title", "Loop 2", "--summary", "Open",
                    "--author", "orch@a")["sirke_id"]
    sp_a = run_json(capsys, "sirke", "spoke", sid1, "--depth", "1", "--axis", "A: premise",
                    "--summary", "Spoke A")["id"]
    sp_b = run_json(capsys, "sirke", "spoke", sid1, "--depth", "1", "--axis", "B - approach",
                    "--summary", "Spoke B")["id"]
    # Prune branch A while loop is running -> loop stays running.
    run_json(capsys, "sirke", "decide", sid1, "--parent", sp_a, "--depth", "1",
             "--status", "pruned", "--summary", "Prune A", "--evidence", "log-a")
    assert run_json(capsys, "sirke", "show", sid1)["loop"]["status"] == "running"
    # Declare winner B, then prune another branch -> loop stays winner!
    run_json(capsys, "sirke", "decide", sid1, "--parent", sp_b, "--depth", "1",
             "--status", "winner", "--winner", sp_b, "--summary", "Ship B", "--evidence", "log-b")
    run_json(capsys, "sirke", "decide", sid1, "--parent", sp_a, "--depth", "1",
             "--status", "pruned", "--summary", "Prune A late", "--evidence", "log-a2")
    loop1 = run_json(capsys, "sirke", "show", sid1)["loop"]
    assert loop1["status"] == "winner" and loop1["winner_record_id"] == sp_b

    # 3. `normalize_axis` rejects loose random text and accepts punctuation separators.
    assert gate.normalize_axis("A: premise") == "A"
    assert gate.normalize_axis("F - source of truth") == "F"
    with pytest.raises(ValueError):
        gate.normalize_axis("a random note")

    # 4. `sirke show ""` returns not found rather than matching an unslugged loop.
    assert run("sirke", "show", "") == 2
    assert "no sirke loop" in capsys.readouterr().err
    assert run("sirke", "show", "   ") == 2
    assert "no sirke loop" in capsys.readouterr().err

    # 5. `--scores` with NaN / Infinity is rejected cleanly in CLI.
    assert run("sirke", "compare", sid1, "--depth", "1", "--summary", "Bad scores",
               "--evidence", "log", "--scores", '{"a": NaN}') == 2
    assert "non-RFC-8259" in capsys.readouterr().err

    # 6. Cross-loop parent / winner / best record references are refused in CLI and fold.
    assert run("sirke", "spoke", sid2, "--parent", sp_a, "--depth", "1", "--axis", "A",
               "--summary", "Cross parent") == 2
    assert "belongs to loop" in capsys.readouterr().err
    assert run("sirke", "decide", sid2, "--depth", "1", "--status", "winner",
               "--winner", sp_b, "--summary", "Cross winner", "--evidence", "log") == 2
    assert "no winner record" in capsys.readouterr().err
    assert run("sirke", "escalate", sid2, "--depth", "1", "--best", sp_b,
               "--summary", "Cross best", "--evidence", "log") == 2
    assert "no best record" in capsys.readouterr().err

    # Direct append cross-loop parent & orphan waiting on refused parent event.
    bad_parent_ev = ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid2,
                       parent_record_id=sp_a, depth=1, axis="A", status="running",
                       author="rogue@a", summary="Cross parent")
    refused_spoke = ev("sirke.spoke", id=store.new_id("R"), sirke_id=sid1,
                       parent_record_id=sid1, depth=1, axis="A", status="running",
                       author="rogue@a", summary="Dup axis A")
    child_of_refused = ev("sirke.verdict", id=store.new_id("R"), sirke_id=sid1,
                          parent_record_id=refused_spoke["id"], status="go", depth=1,
                          author="rev@b", summary="Waits on refused", findings=[], evidence=["e"])
    child_of_refused["ts"] = "2020-01-01T00:00:00.000000Z"
    store.append([bad_parent_ev, child_of_refused, refused_spoke], root)
    rebuilt = index.rebuild(root)
    assert any("belongs to loop" in x for x in rebuilt["anomalies"])
    assert any("already used" in x for x in rebuilt["anomalies"])
    assert any("names unknown record" in x for x in rebuilt["anomalies"])


def test_merged_problem_alias_in_sirke_list_fact_unlink_and_link_collision(root: Path, capsys):
    f = fact("shared")
    p1, p2 = problem("old"), problem("canon")
    a1 = attempt(p1["id"])
    lk_old = ev("fact.link", from_id=p1["id"], to_id=f["id"], edge_type="relates_to", note="older")
    lk_new = ev("fact.link", from_id=p2["id"], to_id=f["id"], edge_type="relates_to", note="newer")
    lk_old["ts"] = "2026-01-01T00:00:00.000000Z"
    lk_new["ts"] = "2026-01-02T00:00:00.000000Z"
    sid = store.new_id("S")
    so = ev("sirke.open", sirke_id=sid, title="Alias loop", author="orch@a", summary="Start",
            problem_id=p1["id"])
    merge = ev("problem.merge", **{"from": p1["id"], "into": p2["id"]})
    store.append([f, p1, p2, a1, lk_old, lk_new, so, merge], root)
    rebuilt = index.rebuild(root)
    assert rebuilt["anomalies"] == []

    # Link collision keeps newer note and earliest created timestamp.
    with closing(index.connect(root)) as con:
        row = con.execute("SELECT note, created FROM fact_links").fetchone()
    assert row["note"] == "newer" and row["created"] == "2026-01-01T00:00:00.000000Z"

    # `sirke list --problem <merged-alias>` resolves to canonical target.
    listed = run_json(capsys, "sirke", "list", "--problem", p1["id"])
    assert [lp["id"] for lp in listed["loops"]] == [sid]

    # Mismatched --problem and --attempt rejected in CLI.
    p3 = problem("unrelated")
    store.append([p3], root)
    assert run("sirke", "open", "--title", "Bad link", "--summary", "Bad",
               "--problem", p3["id"], "--attempt", a1["id"]) == 2
    assert "belongs to problem" in capsys.readouterr().err

    # `fact unlink` works via merged alias ID.
    run_json(capsys, "fact", "unlink", p1["id"], f["id"], "--type", "relates_to")
    assert index.rebuild(root)["fact_links"] == 0



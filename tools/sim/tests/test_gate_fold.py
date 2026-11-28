"""Review fixes: the observation gate in every writer, clock skew, strict schemas."""

import pytest

from helpers import attempt, ev, fact, problem
from kimemory import cli, gate, index, schema, store


def observe(aid, judge="codex@b", evidence="ci log", **extra):
    return ev("attempt.observe", attempt=aid, judge=judge, evidence=evidence,
              fixed=[], missed=[], passed=1, total=1, **extra)


@pytest.mark.parametrize("author, judge", [
    ("claude@h1", "claude"),
    ("claude@h1", "Claude@h2"),
    ("claude@a", "clau​de@a"),
    ("claude@a", "​claude"),
    ("claude@a", "ｃｌａｕｄｅ"),  # fullwidth letters
])
def test_gate_catches_author_variants(author, judge):
    assert "is the author" in gate.refusal(author, judge, "log")


@pytest.mark.parametrize("judge, evidence", [("​", "log"), ("codex", "​⁠ ")])
def test_gate_catches_blank_after_cleaning(judge, evidence):
    assert "blank" in gate.refusal("claude@a", judge, evidence)


def test_gate_passes_a_real_judge():
    assert gate.refusal("claude@a", "codex@b", "pytest 12/12") is None


def _pending(root):
    con = index.open_index(root)
    try:
        return con.execute("SELECT COUNT(*) FROM attempts WHERE observation IS NULL").fetchone()[0]
    finally:
        con.close()


@pytest.mark.parametrize("judge", ["claude", "clau​de@a"])
def test_fold_refuses_self_judgement_from_a_direct_append(root, judge):
    p = problem()
    a = attempt(p["id"], author="claude@a")
    store.append([p, a, observe(a["id"], judge=judge)], root)
    assert _pending(root) == 1
    assert any("is the author" in x for x in index.rebuild(root)["anomalies"])


def test_schema_refuses_whitespace_evidence_on_direct_append(root):
    p = problem()
    a = attempt(p["id"])
    with pytest.raises(schema.SchemaError):
        store.append([p, a, observe(a["id"], evidence="   ")], root)


def test_fold_refuses_format_character_evidence(root):
    p = problem()
    a = attempt(p["id"])
    store.append([p, a, observe(a["id"], evidence="​")], root)
    assert _pending(root) == 1
    assert any("evidence is blank" in x for x in index.rebuild(root)["anomalies"])


def test_cli_refuses_bare_author_name(root, capsys):
    p = problem()
    a = attempt(p["id"], author="claude@h1")
    store.append([p, a], root)
    code = cli.main(["--account", "personal", "--repo", "demo", "observe", a["id"],
                     "--judge", "claude", "--evidence", "log"])
    assert code == 2 and "is the author" in capsys.readouterr().err


def test_clock_skew_observe_before_add_is_kept(root):
    p = problem()
    a = attempt(p["id"])
    o = observe(a["id"])
    o["ts"] = "2020-01-01T00:00:00.000000Z"
    a["ts"] = "2020-01-02T00:00:00.000000Z"
    p["ts"] = "2020-01-03T00:00:00.000000Z"
    store.append([o, a, p], root)
    result = index.rebuild(root)
    assert result["anomalies"] == [] and _pending(root) == 0


def test_orphan_with_no_record_is_reported(root):
    p = problem()
    a = attempt(p["id"])
    store.append([observe(a["id"])], root)
    assert any("names unknown record" in x for x in index.rebuild(root)["anomalies"])


def test_earliest_observation_wins_in_any_order(root):
    p = problem()
    a = attempt(p["id"])
    early, late = observe(a["id"], judge="codex@b"), observe(a["id"], judge="agy@c")
    early["ts"], late["ts"] = "2030-01-01T00:00:00.000000Z", "2030-01-02T00:00:00.000000Z"
    store.append([p, a, late], root)
    index.open_index(root).close()
    store.append([early], root)
    con = index.open_index(root)
    inc = index.content_hash(con)
    con.close()
    assert index.rebuild(root)["hash"] == inc
    con = index.open_index(root)
    row = con.execute("SELECT observation FROM attempts").fetchone()[0]
    assert '"codex@b"' in row


@pytest.mark.parametrize("field, value", [
    ("host", "test-host\n"),
    ("eid", "test-host.E-0123456789ABCDEF\n"),
    ("ts", "2026-11-27T10:00:00.000000Z\n"),
    ("ts", "2026-13-01T10:00:00.000000Z"),
    ("ts", "2026-02-30T10:00:00.000000Z"),
    ("ts", "٢026-01-01T10:00:00.000000Z"),
])
def test_schema_rejects_trailing_newline_and_bad_dates(field, value):
    event = fact()
    event[field] = value
    with pytest.raises(schema.SchemaError):
        schema.validate(event)


@pytest.mark.parametrize("judge", [
    "clau͏de",      # combining grapheme joiner, category Mn
    "claude️",      # variation selector 16
    "ᅟclaude",      # Hangul choseong filler, category Lo
    "cla\U000e0100ude",  # variation selector 17
])
def test_gate_strips_default_ignorable_from_names(judge):
    assert "is the author" in gate.refusal("claude@a", judge, "log")


@pytest.mark.parametrize("evidence", ["ㅤ", "ﾠ", "ᅠ ͏", "️︎"])
def test_gate_treats_default_ignorable_evidence_as_blank(evidence):
    assert gate.refusal("claude@a", "codex@b", evidence) == "the evidence is blank"


def test_gate_keeps_confusable_letters_visible_only():
    # Cyrillic a is a real letter. The gate passes it, and sim show prints both names.
    assert gate.refusal("claude@a", "clаude", "log") is None


def test_cli_refuses_retire_of_unknown_fact(root, capsys):
    store.append([fact()], root)
    code = cli.main(["--account", "personal", "--repo", "demo", "fact", "retire",
                     "test-host.F-0123456789ABCDEF", "--reason", "wrong"])
    assert code == 2 and "no fact" in capsys.readouterr().err
    assert len(store.read_events(root)[0]) == 1

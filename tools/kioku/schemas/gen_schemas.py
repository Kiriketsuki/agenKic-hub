#!/usr/bin/env python3
"""Generate one JSON Schema file per kioku event op.

The schema files are the contract. This script only keeps them in step with
each other, so the shared envelope is written once. Run it after a change and
commit the generated files.
"""

import json
from pathlib import Path

HOST = r"[a-z0-9][a-z0-9-]*"
ULID = r"[0-9A-HJKMNP-TV-Z]{16}"


def rid(letter: str) -> dict:
    return {"type": "string", "pattern": rf"^{HOST}\.{letter}-{ULID}\Z"}


TEXT = {"type": "string", "minLength": 1}
# Non-blank: at least one character that is not whitespace. The fold also drops
# format characters before it checks a judge or evidence (see lib/kioku/gate.py).
NONBLANK = {"type": "string", "minLength": 1, "pattern": r"\S"}
OPT_TEXT = {"type": "string"}
STR_LIST = {"type": "array", "items": TEXT}
NONBLANK_LIST = {"type": "array", "items": NONBLANK}
COUNT = {"type": "integer", "minimum": 0}
POS_COUNT = {"type": "integer", "minimum": 1}
WEIGHT = {"type": "number", "minimum": 0}
NODE_ID = {"type": "string", "pattern": rf"^{HOST}\.[FP]-{ULID}\Z"}
SIRKE_PARENT_ID = {"type": "string", "pattern": rf"^{HOST}\.[SR]-{ULID}\Z"}
EDGE_TYPE = {"enum": ["relates_to", "supersedes", "contradicts", "belongs_to"]}
SIRKE_DEPTH = {"type": "integer", "enum": [0, 1, 2, 3]}
SIRKE_AXIS_OPT = {"enum": ["A", "B", "C", "D", "E", "F", ""]}
SCORES_OBJ = {"type": "object"}

SOURCE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["path", "sha256", "frontmatter"],
    "properties": {
        "path": TEXT,
        "sha256": {"type": "string", "pattern": r"^[0-9a-f]{64}\Z"},
        "frontmatter": OPT_TEXT,
        "key": TEXT,
    },
}

ENVELOPE = {
    "v": {"const": 1},
    "eid": rid("E"),
    "ts": {
        "type": "string",
        "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z\Z",
    },
    "host": {"type": "string", "pattern": rf"^{HOST}\Z"},
    "op": None,
    "actor": TEXT,
    "account": {"type": "string", "pattern": r"^[a-z0-9][a-z0-9_-]{0,31}\Z"},
    "repo": TEXT,
}

OPS = {
    "fact.put": (
        {
            "id": rid("F"),
            "type": {"enum": ["user", "project", "reference"]},
            "name": TEXT,
            "description": OPT_TEXT,
            "body": OPT_TEXT,
            "source": SOURCE,
        },
        ["id", "type", "name", "body"],
    ),
    "fact.retire": ({"id": rid("F"), "reason": TEXT}, ["id", "reason"]),
    "fact.link": (
        {
            "from_id": NODE_ID,
            "to_id": NODE_ID,
            "edge_type": EDGE_TYPE,
            "note": OPT_TEXT,
            "weight": WEIGHT,
        },
        ["from_id", "to_id", "edge_type"],
    ),
    "fact.unlink": (
        {
            "from_id": NODE_ID,
            "to_id": NODE_ID,
            "edge_type": EDGE_TYPE,
            "reason": OPT_TEXT,
        },
        ["from_id", "to_id", "edge_type"],
    ),
    "problem.open": (
        {
            "id": rid("P"),
            "name": TEXT,
            "slug": OPT_TEXT,
            "notes": OPT_TEXT,
            "domain": OPT_TEXT,
            "opened_round": TEXT,
            "source": SOURCE,
        },
        ["id", "name", "opened_round"],
    ),
    "problem.cite": ({"problem": rid("P"), "note": OPT_TEXT}, ["problem"]),
    "problem.close": ({"problem": rid("P"), "reason": TEXT}, ["problem", "reason"]),
    "problem.merge": ({"from": rid("P"), "into": rid("P")}, ["from", "into"]),
    "attempt.add": (
        {
            "id": rid("A"),
            "problem": rid("P"),
            "author": NONBLANK,
            "round": TEXT,
            "sample": OPT_TEXT,
            "accepted": {"type": "boolean"},
            "backfilled": {"type": "boolean"},
            "what": TEXT,
            "axis": {"enum": ["A", "B", "C", "D", "E", "F", ""]},
            "assumption": OPT_TEXT,
            "files": STR_LIST,
            "predicted": STR_LIST,
            "domain": TEXT,
        },
        ["id", "problem", "author", "round", "accepted", "backfilled",
         "what", "files", "predicted", "domain"],
    ),
    "attempt.observe": (
        {
            "attempt": rid("A"),
            "judge": NONBLANK,
            "evidence": NONBLANK,
            "fixed": STR_LIST,
            "missed": STR_LIST,
            "passed": COUNT,
            "total": COUNT,
        },
        ["attempt", "judge", "evidence", "fixed", "missed", "passed", "total"],
    ),
    "sirke.open": (
        {
            "sirke_id": rid("S"),
            "title": NONBLANK,
            "author": NONBLANK,
            "summary": NONBLANK,
            "slug": OPT_TEXT,
            "problem_id": rid("P"),
            "attempt_id": rid("A"),
            "depth": SIRKE_DEPTH,
            "status": {"enum": ["open"]},
            "assumption": OPT_TEXT,
            "findings": STR_LIST,
            "evidence": STR_LIST,
            "max_depth": SIRKE_DEPTH,
            "budget": POS_COUNT,
            "legacy_id": OPT_TEXT,
        },
        ["sirke_id", "title", "author", "summary"],
    ),
    "sirke.verdict": (
        {
            "id": rid("R"),
            "sirke_id": rid("S"),
            "parent_record_id": SIRKE_PARENT_ID,
            "status": {"enum": ["go", "no-go"]},
            "depth": SIRKE_DEPTH,
            "author": NONBLANK,
            "summary": NONBLANK,
            "findings": STR_LIST,
            "evidence": NONBLANK_LIST,
            "problem_id": rid("P"),
            "attempt_id": rid("A"),
            "assumption": OPT_TEXT,
            "legacy_id": OPT_TEXT,
        },
        ["id", "sirke_id", "status", "depth", "author", "summary", "findings", "evidence"],
    ),
    "sirke.spoke": (
        {
            "id": rid("R"),
            "sirke_id": rid("S"),
            "parent_record_id": SIRKE_PARENT_ID,
            "kind": {"enum": ["spoke", "idea", "turn", "postmortem"]},
            "depth": SIRKE_DEPTH,
            "axis": SIRKE_AXIS_OPT,
            "status": {
                "enum": [
                    "open", "running", "passed", "failed",
                    "winner", "pruned", "merged-in", "parked",
                ]
            },
            "author": NONBLANK,
            "summary": NONBLANK,
            "assumption": OPT_TEXT,
            "findings": STR_LIST,
            "evidence": STR_LIST,
            "problem_id": rid("P"),
            "attempt_id": rid("A"),
            "legacy_id": OPT_TEXT,
        },
        ["id", "sirke_id", "depth", "axis", "status", "author", "summary"],
    ),
    "sirke.compare": (
        {
            "id": rid("R"),
            "sirke_id": rid("S"),
            "parent_record_id": SIRKE_PARENT_ID,
            "depth": SIRKE_DEPTH,
            "status": {"enum": ["open", "passed", "failed", "closed"]},
            "author": NONBLANK,
            "summary": NONBLANK,
            "evidence": NONBLANK_LIST,
            "scores": SCORES_OBJ,
            "findings": STR_LIST,
            "problem_id": rid("P"),
            "attempt_id": rid("A"),
            "assumption": OPT_TEXT,
            "legacy_id": OPT_TEXT,
        },
        ["id", "sirke_id", "depth", "author", "summary", "evidence", "scores"],
    ),
    "sirke.decide": (
        {
            "id": rid("R"),
            "sirke_id": rid("S"),
            "parent_record_id": SIRKE_PARENT_ID,
            "depth": SIRKE_DEPTH,
            "status": {"enum": ["winner", "pruned", "merged-in", "parked", "closed", "go"]},
            "author": NONBLANK,
            "summary": NONBLANK,
            "evidence": NONBLANK_LIST,
            "winner_record_id": rid("R"),
            "scores": SCORES_OBJ,
            "findings": STR_LIST,
            "problem_id": rid("P"),
            "attempt_id": rid("A"),
            "assumption": OPT_TEXT,
            "legacy_id": OPT_TEXT,
        },
        ["id", "sirke_id", "depth", "status", "author", "summary", "evidence"],
    ),
    "sirke.escalate": (
        {
            "id": rid("R"),
            "sirke_id": rid("S"),
            "parent_record_id": SIRKE_PARENT_ID,
            "depth": SIRKE_DEPTH,
            "status": {"enum": ["escalated", "parked"]},
            "author": NONBLANK,
            "summary": NONBLANK,
            "evidence": NONBLANK_LIST,
            "best_record_id": rid("R"),
            "findings": STR_LIST,
            "assumption": OPT_TEXT,
            "problem_id": rid("P"),
            "attempt_id": rid("A"),
            "legacy_id": OPT_TEXT,
        },
        ["id", "sirke_id", "depth", "author", "summary", "evidence"],
    ),
}


def schema(op: str, props: dict, required: list) -> dict:
    envelope = {**ENVELOPE, "op": {"const": op}}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"kioku/event/{op}",
        "title": f"kioku event {op}",
        "type": "object",
        "additionalProperties": False,
        "required": list(ENVELOPE) + required,
        "properties": {**envelope, **props},
    }


def main() -> None:
    out = Path(__file__).resolve().parent
    for op, (props, required) in OPS.items():
        path = out / f"{op}.schema.json"
        path.write_text(json.dumps(schema(op, props, required), indent=2) + "\n", encoding="utf-8", newline="\n")
        print(path.name)


if __name__ == "__main__":
    main()

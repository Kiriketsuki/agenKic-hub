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
COUNT = {"type": "integer", "minimum": 0}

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
        path.write_text(json.dumps(schema(op, props, required), indent=2) + "\n")
        print(path.name)


if __name__ == "__main__":
    main()

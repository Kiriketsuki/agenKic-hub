#!/usr/bin/env python3
"""Generate one JSON Schema file per KIMemory event op.

The schema files are the contract. This script only keeps them in step with
each other, so the shared envelope is written once. Run it after a change and
commit the generated files.
"""

import json
from pathlib import Path

HOST = r"[a-z0-9][a-z0-9-]*"
ULID = r"[0-9A-HJKMNP-TV-Z]{16}"


def rid(letter: str) -> dict:
    return {"type": "string", "pattern": rf"^{HOST}\.{letter}-{ULID}$"}


TEXT = {"type": "string", "minLength": 1}
OPT_TEXT = {"type": "string"}
STR_LIST = {"type": "array", "items": TEXT}
COUNT = {"type": "integer", "minimum": 0}

SOURCE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["path", "sha256", "frontmatter"],
    "properties": {
        "path": TEXT,
        "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "frontmatter": OPT_TEXT,
        "key": TEXT,
    },
}

ENVELOPE = {
    "v": {"const": 1},
    "eid": rid("E"),
    "ts": {
        "type": "string",
        "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$",
    },
    "host": {"type": "string", "pattern": rf"^{HOST}$"},
    "op": None,
    "actor": TEXT,
    "account": {"enum": ["personal", "aurrigo"]},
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
            "author": TEXT,
            "round": TEXT,
            "sample": OPT_TEXT,
            "accepted": {"type": "boolean"},
            "backfilled": {"type": "boolean"},
            "what": TEXT,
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
            "judge": TEXT,
            "evidence": TEXT,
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
        "$id": f"kimemory/event/{op}",
        "title": f"KIMemory event {op}",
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

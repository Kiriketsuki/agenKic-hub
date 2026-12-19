"""Stdlib JSON Schema validator for the kioku event schemas.

The runtime must not need pip, so this module checks the keyword subset that
the schema files use. It refuses a schema with any other keyword, so a schema
change cannot pass silently. tests/test_schema.py compares this validator with
the reference jsonschema library on accept and reject cases.
"""

import json
import math
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"
ANNOTATIONS = {"$schema", "$id", "title", "description"}
KEYWORDS = {
    "type", "const", "enum", "pattern", "minLength", "minimum",
    "items", "required", "properties", "additionalProperties",
}
TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v),
}


class SchemaError(ValueError):
    """The event does not match its schema."""


@lru_cache(maxsize=None)
def load(op: str) -> dict:
    path = SCHEMA_DIR / f"{op}.schema.json"
    if not path.is_file():
        raise SchemaError(f"unknown event op: {op!r}")
    schema = json.loads(path.read_text(encoding="utf-8"))
    _check_keywords(schema)
    return schema


def ops() -> list[str]:
    return sorted(p.name[: -len(".schema.json")] for p in SCHEMA_DIR.glob("*.schema.json"))


def _check_keywords(schema: dict) -> None:
    unknown = set(schema) - KEYWORDS - ANNOTATIONS
    if unknown:
        raise SchemaError(f"schema uses unsupported keywords: {sorted(unknown)}")
    for sub in schema.get("properties", {}).values():
        _check_keywords(sub)
    if isinstance(schema.get("items"), dict):
        _check_keywords(schema["items"])


def errors(value, schema: dict, path: str = "$") -> list[str]:
    out: list[str] = []
    if "type" in schema and not TYPES[schema["type"]](value):
        return [f"{path}: expected {schema['type']}"]
    if "const" in schema and value != schema["const"]:
        out.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: expected one of {schema['enum']}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            out.append(f"{path}: shorter than {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: does not match {schema['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            out.append(f"{path}: below {schema['minimum']}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            out += errors(item, schema["items"], f"{path}[{i}]")
    if isinstance(value, dict):
        out += _object_errors(value, schema, path)
    return out


def _object_errors(value: dict, schema: dict, path: str) -> list[str]:
    out = [f"{path}: missing {k!r}" for k in schema.get("required", []) if k not in value]
    props = schema.get("properties", {})
    for key, item in value.items():
        if key in props:
            out += errors(item, props[key], f"{path}.{key}")
        elif schema.get("additionalProperties", True) is False:
            out.append(f"{path}: unexpected key {key!r}")
    return out


def validate(event: dict) -> None:
    """Raise SchemaError when the event does not match the schema for its op.

    The ts pattern checks the shape only. This function also parses ts, so a
    date such as month 13 fails. It also enforces RFC 8259 finite JSON numbers
    across nested objects (rejecting NaN and Infinity, which Python's jsonschema
    accepts on in-memory floats).
    """
    if not isinstance(event, dict) or not isinstance(event.get("op"), str):
        raise SchemaError("event must be an object with a string 'op'")
    problems = errors(event, load(event["op"]))
    if problems:
        raise SchemaError("; ".join(problems))
    try:
        json.dumps(event, allow_nan=False)
    except ValueError as error:
        raise SchemaError(f"$: non-RFC-8259 number: {error}") from None
    try:
        datetime.strptime(event["ts"], TS_FORMAT)
    except ValueError as error:
        raise SchemaError(f"$.ts: not a real time: {error}") from None

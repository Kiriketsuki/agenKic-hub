# MCP Audit Checklist and Measurement Reference

## Measuring tools/list baseline

Compute rough token cost from the compact JSON payload of `tools/list`:

`rough_tokens = ceil(json_bytes / 4)`

Inspect `.mcp.json` or `mcp_config.json` for server names only. Never read or print `.env*` files, private keys, or credential blocks.

```bash
# List MCP server names without reading env or secret fields
jq '.mcpServers | keys' .mcp.json

# Capture tools/list over stdio (one JSON-RPC message per line)
printf '%s\n%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"audit","version":"1.0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  | <server-command> > /tmp/tools-list.jsonl

# Capture tools/list over Streamable HTTP (MCP 2025-03-26; pass token via env, never inline)
MCP_HEADERS=(
  -H "Accept: application/json, text/event-stream"
  -H "Content-Type: application/json"
)
if [ -n "${MCP_TOKEN:-}" ]; then
  MCP_HEADERS+=(-H "Authorization: Bearer $MCP_TOKEN")
fi

curl -fsS -D /tmp/mcp-headers.txt "${MCP_HEADERS[@]}" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"audit","version":"1.0"}}}' \
  "$MCP_URL" > /dev/null

MCP_SESSION_ID="$(awk '{line=$0; sub(/\r$/,"",line); if (tolower(line) ~ /^mcp-session-id:[ \t]*/) {sub(/^[^:]*:[ \t]*/,"",line); sub(/[ \t]+$/,"",line); sid=line}} END{print sid}' /tmp/mcp-headers.txt)"
if [ -n "$MCP_SESSION_ID" ]; then
  MCP_HEADERS+=(-H "Mcp-Session-Id: $MCP_SESSION_ID")
fi

curl -fsS "${MCP_HEADERS[@]}" \
  -d '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  "$MCP_URL" > /dev/null

curl -fsS "${MCP_HEADERS[@]}" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  "$MCP_URL" > /tmp/tools-list.out

# Measure tool budget, description lengths, annotations, and schema defects
# Pass /tmp/tools-list.jsonl (stdio) or /tmp/tools-list.out (Streamable HTTP)
python3 -I - /tmp/tools-list.out <<'PY'
import json
import math
import sys

MAP_KEYS = (
    "properties",
    "$defs",
    "definitions",
    "patternProperties",
    "dependentSchemas",
    "dependencies",
)
SINGLE_KEYS = (
    "items",
    "additionalItems",
    "additionalProperties",
    "unevaluatedItems",
    "unevaluatedProperties",
    "propertyNames",
    "contains",
    "contentSchema",
    "not",
    "if",
    "then",
    "else",
)
LIST_KEYS = ("prefixItems", "anyOf", "oneOf", "allOf")


def parse_docs(raw):
    text = raw.lstrip("\ufeff")
    stripped = text.strip()
    if not stripped:
        return []
    try:
        return [json.loads(stripped)]
    except json.JSONDecodeError:
        pass

    docs = []
    sse_lines = []

    def flush_sse():
        if not sse_lines:
            return
        blob = "\n".join(sse_lines).strip()
        sse_lines.clear()
        if blob:
            try:
                docs.append(json.loads(blob))
            except json.JSONDecodeError:
                pass

    for line in text.splitlines():
        if line == "":
            flush_sse()
            continue
        if line.startswith(":"):
            continue
        if line.startswith("data:"):
            val = line[5:]
            sse_lines.append(val[1:] if val.startswith(" ") else val)
            continue
        if line == "data":
            sse_lines.append("")
            continue
        if line.startswith(("event:", "id:", "retry:")) or line in ("event", "id", "retry"):
            continue
        flush_sse()
        s = line.strip()
        if s.startswith(("{", "[")):
            try:
                docs.append(json.loads(s))
            except json.JSONDecodeError:
                pass

    flush_sse()
    return docs


def extract_tools(docs):
    for doc in docs:
        if isinstance(doc, list):
            for item in doc:
                if isinstance(item, dict):
                    res = item.get("result")
                    if isinstance(res, dict) and isinstance(res.get("tools"), list):
                        return res["tools"]
            if all(isinstance(item, dict) and "jsonrpc" not in item for item in doc):
                return doc
            continue
        if not isinstance(doc, dict):
            continue
        candidate = doc.get("result", doc)
        if isinstance(candidate, dict) and isinstance(candidate.get("tools"), list):
            return candidate["tools"]
    return None


def iter_subschemas(node):
    if not isinstance(node, dict):
        return
    yield node
    for key in MAP_KEYS:
        mapping = node.get(key)
        if isinstance(mapping, dict):
            for sub in mapping.values():
                yield from iter_subschemas(sub)
    for key in SINGLE_KEYS:
        sub = node.get(key)
        if isinstance(sub, dict):
            yield from iter_subschemas(sub)
        elif key == "items" and isinstance(sub, list):
            for item in sub:
                yield from iter_subschemas(item)
    for key in LIST_KEYS:
        items = node.get(key)
        if isinstance(items, list):
            for item in items:
                yield from iter_subschemas(item)


def is_object_schema(node):
    t = node.get("type")
    if t == "object" or (isinstance(t, list) and "object" in t):
        return True
    return isinstance(node.get("properties"), dict)


def is_strict_schema(schema):
    if not isinstance(schema, dict):
        return False
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        return False
    for sub in iter_subschemas(schema):
        if is_object_schema(sub) and sub.get("additionalProperties") is not False:
            return False
    return True


raw = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
tools = extract_tools(parse_docs(raw))
if tools is None:
    print("error: no tools array found in input", file=sys.stderr)
    sys.exit(1)

compact = json.dumps(tools, separators=(",", ":"), ensure_ascii=False)
json_bytes = len(compact.encode("utf-8"))
descs = [len(t.get("description") or "") for t in tools]
ann_keys = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
ann = {k: {"true": 0, "false": 0, "missing": 0} for k in ann_keys}
defects = {
    "root_combinator": [],
    "not_strict": [],
    "has_dollar_schema": [],
    "has_title": [],
    "suspected_sibling_leak": [],
}

for tool in tools:
    name = tool.get("name", "<unnamed>")
    hints = tool.get("annotations") or {}
    for key in ann_keys:
        val = hints.get(key)
        bucket = "true" if val is True else "false" if val is False else "missing"
        ann[key][bucket] += 1
    schema = tool.get("inputSchema")
    if not isinstance(schema, dict):
        schema = {}
    has_root_combo = any(k in schema for k in ("anyOf", "oneOf", "allOf"))
    if has_root_combo:
        defects["root_combinator"].append(name)
    if not is_strict_schema(schema):
        defects["not_strict"].append(name)
    if any("$schema" in sub for sub in iter_subschemas(schema)):
        defects["has_dollar_schema"].append(name)
    if any("title" in sub for sub in iter_subschemas(schema)):
        defects["has_title"].append(name)
    if has_root_combo and (schema.get("properties") or {}):
        defects["suspected_sibling_leak"].append(name)

print(json.dumps({
    "tool_count": len(tools),
    "json_bytes": json_bytes,
    "rough_tokens": math.ceil(json_bytes / 4),
    "avg_desc_chars": round(sum(descs) / len(descs), 1) if descs else 0,
    "max_desc_chars": max(descs, default=0),
    "over_250_desc": [t.get("name") for t in tools if len(t.get("description") or "") > 250],
    "annotations": ann,
    "schema_defects": defects,
}, indent=2))
PY
```

Some stdio servers need synchronous handshake order or an open pipe until responses flush. For those servers, use a small client harness instead of immediate stdin EOF.

Also inspect multi-mode schemas manually for unrelated optional fields that belong only to another mode.

## ToolAnnotations matrix by operation class

When a tool omits `ToolAnnotations`, MCP clients assume conservative defaults (`readOnlyHint: false`, `destructiveHint: true`, `idempotentHint: false`, `openWorldHint: true`). Set all four booleans on every tool.

| Operation class | `readOnlyHint` | `destructiveHint` | `idempotentHint` | `openWorldHint` |
|---|---|---|---|---|
| `read` / `list` / `get` | `true` | `false` | `true` | `false` for local or fixed store, `true` for external API |
| `search` / `query` | `true` | `false` | `true` | `false` for local index, `true` for web or external search |
| `create` | `false` | `false` | `false` (`true` with idempotency key) | Depends on local vs network boundary |
| `idempotent_update` / `put` | `false` | `false` (`true` if full replace drops omitted fields) | `true` | Depends on local vs network boundary |
| `delete` / `drop` | `false` | `true` | `true` if repeat call is a no-op, else `false` | Depends on local vs network boundary |
| `local_vs_network` | Match write class | Match destructive class | Match repeat behavior | `false` for local files or single workspace DB, `true` for external APIs or arbitrary URLs |

## Dynamic integration test checklist

- Fetch `tools/list` from the running server inside the test suite.
- Assert deterministic tool ordering across repeated `tools/list` calls.
- Fail the test suite when any advertised tool lacks an integration test case.
- Assert that every advertised tool carries all four `ToolAnnotations` as explicit booleans.
- Assert that every `inputSchema` sets `additionalProperties: false` with no root `anyOf`, `oneOf`, or `allOf`, no `$schema`, and no boilerplate `title`.
- Run at least one end-to-end `tools/call` test per advertised tool.
- Test every narrowing mode over HTTP query params (`?read_only=true`, `?toolsets=...`) and stdio flags or env vars (`--read-only`, `--toolsets=...`, `MCP_READ_ONLY`, `MCP_TOOLSETS`).
- Test disabled feature flags and scoped tokens so `tools/list` hides unavailable tools and server `instructions` omit them.
- Assert that `tools/call` rejects unknown keys, disabled tools, write tools in `read_only` mode, and out-of-toolset calls before reaching any backend handler.
- Assert response payload caps and continuation fields (`truncated`, `next_cursor`, `total_count`, or filter hints).
- Assert actionable `isError: true` responses without raw stack traces or echoed secrets.

## Before and after metrics template

Print this summary table after completing the refactor and integration suite:

| Metric | Before | After | Target |
|---|---|---|---|
| Tool count | `<before>` | `<after>` | `< 25` |
| `tools/list` JSON bytes | `<before>` | `<after>` | Minimized |
| `tools/list` rough tokens (`ceil(bytes / 4)`) | `<before>` | `<after>` | `< 6,000` |
| Average description length (chars) | `<before>` | `<after>` | `<= 250` |
| Maximum description length (chars) | `<before>` | `<after>` | `<= 250` |
| Tools with all four `ToolAnnotations` | `<before>` | `<after>` | `100%` |
| Tools with `readOnlyHint: true` | `<before>` | `<after>` | Explicit read set |
| Tools with `destructiveHint: true` | `<before>` | `<after>` | Deletes/overwrites only |
| Schemas with root `anyOf`/`oneOf`/`allOf` | `<before>` | `<after>` | `0` |
| Schemas missing `additionalProperties: false` | `<before>` | `<after>` | `0` |
| Schemas with `$schema` or boilerplate `title` | `<before>` | `<after>` | `0` |
| Dynamic `tools/list` integration coverage | `<before>` | `<after>` | `100%` |

# MCP Audit Checklist and Measurement Reference

## Measuring tools/list baseline

Compute rough token cost from the compact JSON payload of `tools/list`:

`rough_tokens = ceil(json_bytes / 4)`

Inspect `.mcp.json` or `mcp_config.json` for server names only. Never read or print `.env*` files, private keys, or credential blocks.

```bash
# List MCP server names without reading env or secret fields
jq '.mcpServers | keys' .mcp.json

# Capture tools/list over stdio (one JSON-RPC message per line)
printf '%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"audit","version":"1.0"}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  | <server-command> > /tmp/tools-list.jsonl

# Capture tools/list over Streamable HTTP (pass token via env, never inline)
curl -fsS -H "Authorization: Bearer $MCP_TOKEN" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  "$MCP_URL" > /tmp/tools-list.json

# Measure tool budget, description lengths, annotations, and schema defects
python3 -I - /tmp/tools-list.jsonl <<'PY'
import json
import math
import sys

def walk_keys(node, target):
    if isinstance(node, dict):
        if target in node:
            return True
        return any(walk_keys(v, target) for v in node.values())
    if isinstance(node, list):
        return any(walk_keys(v, target) for v in node)
    return False

raw = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
try:
    docs = [json.loads(raw)]
except json.JSONDecodeError:
    docs = [json.loads(line) for line in raw.splitlines() if line.strip().startswith("{")]

tools = []
for doc in docs:
    if isinstance(doc, list):
        tools = doc
        break
    candidate = doc.get("result", doc)
    if isinstance(candidate, dict) and isinstance(candidate.get("tools"), list):
        tools = candidate["tools"]
        break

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
    schema = tool.get("inputSchema") or {}
    has_root_combo = any(k in schema for k in ("anyOf", "oneOf", "allOf"))
    if has_root_combo:
        defects["root_combinator"].append(name)
    if schema.get("type") == "object" and schema.get("additionalProperties") is not False:
        defects["not_strict"].append(name)
    if walk_keys(schema, "$schema"):
        defects["has_dollar_schema"].append(name)
    if walk_keys(schema, "title"):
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
| Average description length (chars) | `<before>` | `<after>` | `< 250` |
| Maximum description length (chars) | `<before>` | `<after>` | `<= 250` |
| Tools with all four `ToolAnnotations` | `<before>` | `<after>` | `100%` |
| Tools with `readOnlyHint: true` | `<before>` | `<after>` | Explicit read set |
| Tools with `destructiveHint: true` | `<before>` | `<after>` | Deletes/overwrites only |
| Schemas with root `anyOf`/`oneOf`/`allOf` | `<before>` | `<after>` | `0` |
| Schemas missing `additionalProperties: false` | `<before>` | `<after>` | `0` |
| Schemas with `$schema` or boilerplate `title` | `<before>` | `<after>` | `0` |
| Dynamic `tools/list` integration coverage | `<before>` | `<after>` | `100%` |

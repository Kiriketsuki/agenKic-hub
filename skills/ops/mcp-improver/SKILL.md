---
name: mcp-improver
description: >-
  Audit, redesign, or build an MCP server tool surface to cut token bloat,
  prevent tool confusion, and enforce per-caller access gates. Use when an MCP
  server exceeds 25 tools, bloats tools/list, omits ToolAnnotations, accepts
  unknown arguments, or returns oversized payloads (/mcp-improver). Also use
  when fixing leaked sibling schema fields or designing a new MCP server. Runs
  an audit-first baseline and supports --audit-only. Not for host harness loops,
  hooks, or client configs (use harness-audit), prompt prose and rules (use
  prompt-audit), or Claude Code config security checks (use security-scan).
user-invocable: true
argument-hint: "[<server-path-or-command>] [--audit-only]"
license: "MIT"
---

# MCP Improver

Oversized `tools/list` responses burn context tokens before a turn starts. Overlapping tools, leaked schema fields, missing annotations, and unguarded handlers cause selection errors and unsafe calls.

## Scope boundaries

Keep sibling audits separate from MCP server design and hardening:

- Use `harness-audit` for host harness loops, lifecycle hooks, and client settings.
- Use `prompt-audit` for prompt prose, rules, and skill files.
- Use `security-scan` for Claude Code config security checks via AgentShield.

## Safety and audit-first gate

- **Protect secrets:** Never read or print `.env*`, credential files, private keys, or `.mcp.json` secret blocks. When inspecting `.mcp.json` or `mcp_config.json`, read only server names.
- **Summarize logs by count:** When 30-day tool-call logs or traces exist, report only call volume, error rate, and retries. Never quote payloads or user data.
- **Plan new servers from workflows:** When building from scratch, map the main repository user workflows to the minimal tool set before writing handlers.
- **Report before editing:** Present baseline metrics and the proposed tool tree before changing code. If the caller passes `--audit-only`, stop after the report.

## Baseline measurement

Dump `tools/list` from the target server. When no local runtime starts, inspect registered tool definitions statically and state that limit in the report.

Record these baseline values using the script in [references/audit-checklist.md](references/audit-checklist.md):

- **Budget:** Tool count, compact JSON byte size, and rough token count (`ceil(bytes / 4)`).
- **Descriptions:** Average and maximum character length, plus any description over 250 characters.
- **Annotations:** Counts for `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`, including omitted entries.
- **Schema defects:** Root `anyOf`, `oneOf`, or `allOf`, leaked sibling fields, missing strictness, `$schema`, and boilerplate `title` keys.

## Workflow

### Step 1: Tool count and grouping

- Keep the default advertised set under 25 tools and `tools/list` under 6,000 tokens.
- Collapse related endpoint clusters into one tool with optional parameters or mode flags instead of 1:1 endpoint wrapping.
- Omit one-time setup or initialization tools that the server can run internally at startup.
- Split distinct jobs so reads stay separate from writes, and structured lookups stay separate from free-text search.
- Emit `tools/list` in deterministic alphabetical order by tool name so prompt caches stay stable.

### Step 2: Per-caller scoping and server-side enforcement

- Hide tools for disabled features. Filter static or scoped tokens down to the tools each caller can invoke.
- Support opt-in narrowing over HTTP query parameters (`?read_only=true`, `?toolsets=...`).
- Support matching stdio flags and environment variables (`--read-only`, `--toolsets=...`, `MCP_READ_ONLY`, `MCP_TOOLSETS`).
- Build server `instructions` dynamically from the active tool set so `instructions` never name hidden tools.
- Enforce identical feature-flag, token-scope, `read_only`, and `toolsets` gates inside `tools/call` before touching any backend. Hiding a tool in `tools/list` does not authorize calls.

### Step 3: Annotations and read/write split

- Set all four `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) explicitly on every tool.
- MCP clients treat omitted annotations conservatively (`readOnlyHint: false`, `destructiveHint: true`, `idempotentHint: false`, `openWorldHint: true`).
- Never mix reads and writes inside one tool.
- Set `destructiveHint: true` only on deletes, drops, overwrites, and hard-to-undo actions. See [references/audit-checklist.md](references/audit-checklist.md) for the operation-class matrix.

### Step 4: Schemas and input safety

- Make every `inputSchema` a flat strict object (`additionalProperties: false`, Zod `.strict()`, or Pydantic `extra="forbid"`).
- Remove root `anyOf`, `oneOf`, and `allOf` combinators.
- Remove leaked sibling fields left behind by flattened unions or shared parameter bags. Split incompatible variants into distinct tools when fields diverge.
- Strip `$schema` and boilerplate `title` keys from advertised schemas.
- Reject unknown keys inside `tools/call` before touching any backend.
- Never accept secrets, raw credentials, or auth tokens in tool arguments.

### Step 5: Naming and descriptions

- Use plain `verb_noun` names (`list_projects`, `get_deployment`, `execute_sql`) instead of `area_action` prefixes.
- Keep every description at most 250 characters.
- State what the tool does, when to pick it over its closest sibling, and any non-obvious default.
- Never repeat parameter definitions already in `inputSchema`.

### Step 6: Response size and structured errors

- Strip internal metadata, redundant envelopes, and null boilerplate from tool responses.
- Cap response payload sizes using a deterministic byte or row limit.
- Return explicit continuation fields (`truncated`, `next_cursor`, `total_count`, or narrow-filter hints) when trimming output.
- Return actionable `isError: true` errors with recovery hints. Omit raw stack traces and never echo secrets.

## Audit report format

Before changing code (or as the final output for `--audit-only`), present these four sections:

1. **Baseline metrics:** The measured `tools/list` budget, description stats, annotation counts, and schema defects.
2. **Usage counts (when logs exist):** 30-day call volume, error rate, and retry counts without quoting payloads.
3. **Proposed tool tree:** Each grouped `verb_noun` tool, its toolset, its read/write class, and all four planned `ToolAnnotations`.
4. **Access and schema gaps:** Missing server-side `tools/call` gates, non-strict schemas, or leaked sibling fields.

## Integration test and metrics gate

Verify every MCP server change with a dynamic integration test suite and a before/after metrics table:

1. **Dynamic coverage check:** Fetch `tools/list` from the server under test. Fail the suite when any advertised tool lacks test coverage.
2. **End-to-end tool checks:** Exercise every active tool and every narrowing mode (`read_only`, `toolsets`, disabled feature flags, scoped tokens).
3. **Server-side rejection checks:** Assert that `tools/call` rejects unknown keys and hidden or out-of-scope tools before reaching any backend handler.
4. **Payload and error checks:** Assert response size caps, truncation metadata, and structured `isError: true` errors without stack traces.
5. **Metrics report:** Print the before/after table from [references/audit-checklist.md](references/audit-checklist.md) covering tool count, `tools/list` tokens, description lengths, annotation counts, and schema defects.

# Harness Target Playbooks

Use this guide in Steps 0, 1, and 4 to audit T3 Code, Antigravity (agy),
Codex CLI, Claude Code, OpenCode, or custom agent runtimes.

## T3 Code and Deva Code

### Surfaces and exclusions

- **Project surfaces**: `.t3/` configs or workflows, repository `workflows/`
  scripts, shared `AGENTS.md` / `CLAUDE.md` / `GEMINI.md`, and T3
  orchestration skills (such as thread-naming or delegation skills).
- **User-level surfaces (only when named in scope)**:
  - `~/.t3/workflows/` and `~/.deva-code/` non-secret UI or provider metadata
  - `~/.t3/userdata/model-manifest.json`
  - Non-secret keys in `~/.t3/userdata/settings.json`: `defaultModelSelection`,
    `fallbackModelSelection`, `reviewGuideModelSelection`, `favorites`,
    `providerInstances` (enabled/model fields only), `projectSettingsOverrides`,
    `idleCompaction`, `autoResumeLimitedThreads`, `snoozeLimitedThreads`,
    `reviewGuidesEnabled`, `workflowsEnabled`, `linkedEnvironmentsEnabled`.
  - Nested provider configs under `~/.t3/userdata/providers/` and
    `~/.deva-code/userdata/providers/` (for example, `antigravity/*/config/`).
  - `~/.t3/userdata/logs/` (counts and error classes only. Never quote lines).
- **Never read**: `~/.t3/userdata/secrets/`, `~/.t3/service.env`,
  `~/.t3/userdata/clerk/`, `~/.t3/userdata/server-runtime.json`, `statev2.sqlite`
  user message content (unless the user explicitly names transcript counts),
  and any MCP token, header, or env secret.

### T3 Code audit checks

| Pattern | Mechanism | Action |
|---|---|---|
| Retired or stale models in `defaultModelSelection`, `fallbackModelSelection`, `reviewGuideModelSelection`, `favorites`, or `projectSettingsOverrides` | Threads inherit older models or fail over to mismatched capability tiers | `re-set` or `flag` stale model selections against `model-manifest.json` |
| Nested provider config drift (`~/.t3/userdata/providers/antigravity/*/config/` or `~/.deva-code/userdata/providers/antigravity/*/config/` diverging from `~/.gemini/config/`) | Antigravity runs with different rules, skills, or hooks inside T3 or Deva Code than in standalone CLI | `flag` the divergence and run `setup/relink.sh --providers` to align canonical symlinks |
| Polling delegated tasks (`task_status` loops, shell `sleep`, timers) in orchestration prompts or workflow scripts | Burns turns and tokens while T3 delivers completion notifications reactively | `rewrite` to wait on reactive notifications and follow the delegate's `next` |
| Reusing `t3_thread_send` for fresh review rounds or delegating trivial one-file fixes | Pollutes reviewer context with prior bias or pays full child startup cost for tiny edits | `rewrite` to start a fresh `delegate_task` for new reviews and fix small items directly |
| Missing `isolation: "worktree"` for parallel writing delegates or shell-created worktrees in delegate prompts | Parallel writers clobber files or leave T3 worktree state unbound | `rewrite` to use `isolation: "worktree"` or `workspaceStrategy` |
| Unbounded or untiered workflow fan-out (`workflows/*.mjs` inheriting flagship models for every child) | Multiplies cost per task across trivial fan-out steps | `flag` or `rewrite` to tier child models by task complexity and bound retry rounds |
| Unmeasured `idleCompaction` or `autoResumeLimitedThreads` overrides | Premature compaction or noisy auto-resumes without measured gain | Class 3: report as `measure` unless a setting is invalid |

## Antigravity (agy)

### Surfaces and exclusions

- **Project surfaces**: `GEMINI.md`, `AGENTS.md`, `.agents/` (also `.agent/`,
  `_agents/`, `_agent/`): `rules/*.md`, `rules.json`, `skills/*/SKILL.md`,
  `skills.json`, `plugins/*/plugin.json`, `plugins.json`, `hooks.json`, and
  referenced hook scripts.
- **User-level surfaces (only when named in scope)**: `~/.gemini/config/`
  (`GEMINI.md`, `AGENTS.md`, `rules/`, `skills/`, `plugins/`, `hooks.json`,
  hook scripts) and T3-hosted `~/.t3/userdata/providers/antigravity/*/config/`.
- **Never read**: secret values in `mcp_config.json` (inspect server names
  only with `jq '.mcpServers | keys'`), OAuth tokens, `.env*`, and keys.

### Antigravity audit checks

| Pattern | Mechanism | Action |
|---|---|---|
| Rule file over 24,000 bytes (after `@[label](path)` includes) | Antigravity truncates the file on a line boundary, dropping tail constraints silently | `High`: `rewrite` or split into smaller rules or on-demand skills |
| Global and `always_on` rules exceeding the 20,000-token aggregate budget (`defaultRulesBudget`) | Over-budget rules demote from inline text to file-path pointers | `High`: move situational rules to `trigger: model_decision` or on-demand skills |
| `Stop` hook returning `decision: "continue"` without checking `continuationActive` | Causes an infinite continuation loop at turn end | `High`: `rewrite` hook to guard on `continuationActive` |
| Deprecated `ephemeralMessage` in `PreInvocation` or `PostInvocation` hooks, or plain-string `systemMessage` | `ephemeralMessage` is deprecated, and `systemMessage` requires the nested object `{"systemMessage": "..."}` | `High`: `rewrite` to the nested `systemMessage` contract |
| `PreInvocation` or `PostInvocation` hooks injecting reminders on every invocation | Multiplies token cost and churns prompt context on every model call | `rewrite` to inject once at `SessionStart` or gate on a real condition |
| Slow synchronous hooks in `hooks.json` (all agy hooks run synchronously with a 30s default timeout) | Blocks every tool call or invocation in the main loop | `flag` or `rewrite` to narrow `matcher`, move heavy work out of hot events, or fail open safely |
| `PreToolUse` `overwrite` assuming nested deep merge | `overwrite` runs a shallow top-level merge and replaces whole nested objects | `High`: `rewrite` hook output to supply the complete top-level key value |
| Stale entries in `skills.json`, `plugins.json`, or `rules.json`, or huge always-loaded MCP catalog in `mcp_config.json` | Broken paths fail silently and large MCP catalogs inflate every request | `remove` stale entries and `flag` oversized MCP server lists |

## Codex CLI

### Surfaces and exclusions

- **Project surfaces**: `AGENTS.md`, `AGENTS.override.md`,
  `.agents/skills/*/SKILL.md`, project `.codex/` configs or rules.
- **User-level surfaces (only when named in scope)**: `~/.codex/AGENTS.md`,
  `~/.codex/hooks.json`, `~/.codex/hooks/`, `~/.codex/rules/*.rules`,
  `~/.codex/memories/`, `~/.codex/skills/`, `~/.agents/skills/*/SKILL.md`, and
  non-secret keys in `~/.codex/config.toml` (model, reasoning effort, sandbox,
  approval policy, `[hooks.state]`, `[notice.model_migrations]`, `[projects]`).
  When transcript analysis is in scope: `~/.codex/session_index.jsonl`,
  `~/.codex/sessions/`, and `~/.codex/log/` (counts and tool-confusion patterns
  only. Never quote content).
- **Never read**: `~/.codex/auth.json`, `[mcp_servers.*.env]` or any API key or
  token in `config.toml`, `.env*`, and keys.

### Codex CLI audit checks

| Pattern | Mechanism | Action |
|---|---|---|
| Plain-text hook script wired directly in `~/.codex/hooks.json` without a JSON adapter | Codex parses non-empty hook stdout as JSON. Raw text breaks parsing or fails silently | `High`: `rewrite` hook command to run through a JSON-normalizing wrapper |
| Untrusted, disabled, or broken hook entries in `config.toml` `[hooks.state]` pointing to missing scripts | Hooks silently fail to fire or throw startup noise | `remove` dead entries or `flag` untrusted hooks that need `/hooks` approval |
| Stale model pins or carried-over `model_reasoning_effort` in `config.toml` or `[notice.model_migrations]` | Effort levels do not map identically across model generations | Class 3: report effort as `measure` and `flag` retired model pins |
| Divergent duplicate skills across `~/.agents/skills/` and `~/.codex/skills/` | Loading precedence masks updates and creates inconsistent behavior | `flag` duplicates and recommend symlinking to one canonical source |
| `AGENTS.override.md` shadowing repository `AGENTS.md` without noting what it overrides | Drops repo conventions silently in subdirectories | `flag` or `rewrite` so shared repo rules stay active |
| Bloated `[projects."..."]` entries for deleted worktrees or overly broad `~/.codex/rules/*.rules` | Clutters config or weakens command approval boundaries | `flag` stale worktree entries and overly permissive prefix rules |
| Standalone `~/.codex/hooks.json` regular file diverging from canonical hooks or missing `Stop` / safety guards | Hook fixes in one harness silently miss Codex runs | `rewrite` to symlink `~/.codex/hooks.json` and align `PreToolUse` and `Stop` entries |

## Claude Code

### Surfaces and exclusions

- **Project surfaces**: `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`,
  `.claude/rules/`, `.claude/skills/`, `.claude/agents/`, `.claude/commands/`,
  `.claude/hooks/`.
- **User-level surfaces (only when named in scope)**: `~/.claude/CLAUDE.md`,
  `~/.claude/rules/`, `~/.claude/skills/`, `~/.claude/agents/`,
  `~/.claude/commands/`, `~/.claude/hooks/`, `~/.claude/projects/*/memory/`.
- **Never read**: `.claude/settings*.json` secret/env entries, `.mcp.json`
  entries beyond server names (`jq '.mcpServers | keys'`), credentials,
  `.env*`, and keys.

### Claude Code audit checks

| Pattern | Mechanism | Action |
|---|---|---|
| `PreToolUse` or `PostToolUse` hook writing plain text to stdout on exit 0 | Stdout on exit 0 goes only to the debug log. Claude never sees it | `High`: `rewrite` to exit 2 with stderr to block, or emit `hookSpecificOutput.additionalContext` JSON on stdout |
| `Stop` hook blocking without checking `stop_hook_active` | Traps the session in an infinite stop-block loop | `High`: `rewrite` to allow stop when `stop_hook_active` is true |
| `SessionStart` hook with non-idempotent side effects on resume or compaction | Repeats file appends, branch creation, or duplicate context on every resume | `High`: `rewrite` to make idempotent or gate on startup source |
| Heavy Bash `PreToolUse` hook missing a narrow `if` permission filter | Runs on every shell command and slows every turn | `rewrite` to scope the hook with a narrow command matcher or `if` rule |
| Skill file containing `$` before a digit outside fenced code blocks | Skill loader substitutes `$0`..`$9` as argument placeholders | `High`: `rewrite` currency or examples (for example, `USD 0.05`) |
| Safety hook failing open when `jq` or a dependency is missing | Silently bypasses a security or pre-push guard | `High`: `rewrite` safety hooks to fail closed (exit 2) and keep advisory hooks failing open |
| Shell alias or wrapper passing `--dangerously-skip-permissions`, or `settings.local.json` accumulating one-off `permissions.allow` rules | Bypasses `autoMode` protections or cements broad one-off shell allows | `High`: switch to `--permission-mode auto`, clear stale local allows, add `Read` secret deny rules, and include `$defaults` plus `classifyAllShell` in `autoMode` |

## OpenCode and custom agent harnesses

- **OpenCode**: check `AGENTS.md` and non-secret keys in
  `~/.config/opencode/opencode.json` for retired models, stale provider
  mappings, missing `"permission"` rules (`read` / `bash` guards), stale command
  signature footers, and duplicate instructions against Claude/Codex configs.
- **Custom agent harnesses**: apply all four groups in
  [references/harness-patterns.md](harness-patterns.md) across loop bounds,
  tool wrappers, compaction, subagent routers, caching, and error handling.
  This covers Anthropic, OpenAI, Google GenAI, LangGraph, and custom loops.

# Harness Prompt Surfaces

Use this guide in Step 0 and Step 1 to inventory every prompt, rule, skill, and
instruction file for each harness, while skipping secret-bearing files.

## Quick discovery matrix

| Harness | Project surfaces | User-level surfaces (only when named in scope) | Secret and excluded files |
|---|---|---|---|
| **Claude Code** | `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude/rules/`, `.claude/skills/*/SKILL.md`, `.claude/agents/`, `.claude/commands/`, `.claude/output-styles/` | `~/.claude/CLAUDE.md`, `~/.claude/rules/`, `~/.claude/skills/`, `~/.claude/agents/`, `~/.claude/commands/`, `~/.claude/projects/*/memory/` | `.claude/settings*.json`, `.mcp.json` (server names only), `.env*`, credentials, keys |
| **Codex CLI** | `AGENTS.md`, `AGENTS.override.md`, `.agents/skills/*/SKILL.md`, `.codex/` instructions or rules | `~/.codex/AGENTS.md`, `~/.codex/rules/`, `~/.codex/skills/`, `~/.codex/memories/`, `~/.agents/skills/*/SKILL.md` | `~/.codex/auth.json`, token or env sections in `~/.codex/config.toml`, `.env*`, keys |
| **Antigravity (agy)** | `GEMINI.md`, `AGENTS.md`, `.agents/` (and `.agent/`, `_agents/`, `_agent/`): `rules/*.md`, `rules.json`, `skills/*/SKILL.md`, `skills.json`, `plugins/*/plugin.json`, `plugins.json` | `~/.gemini/config/` (`GEMINI.md`, `AGENTS.md`, `rules/`, `skills/`, `plugins/`), T3-hosted `~/.t3/userdata/providers/antigravity/*/config/` | `mcp_config.json` (server names only), OAuth/token caches, `.env*`, keys |
| **T3 Code** | Project `.t3/` configs or workflows, shared `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` loaded by threads, orchestration skills | `~/.t3/workflows/`, `~/.t3/userdata/model-manifest.json`, non-secret routing keys in `~/.t3/userdata/settings.json`, nested provider configs under `~/.t3/userdata/providers/` | `~/.t3/userdata/secrets/`, `~/.t3/service.env`, `~/.t3/userdata/clerk/`, `~/.t3/userdata/server-runtime.json`, MCP secrets |
| **OpenCode** | `AGENTS.md`, `.opencode/` instructions or agents | `~/.config/opencode/AGENTS.md`, non-secret keys in `opencode.json` | API keys, provider credentials, `.env*` |
| **Cursor** | `.cursorrules`, `.cursor/rules/*.mdc`, `AGENTS.md` | User-level rules only when explicitly named | `.env*`, MCP auth tokens |
| **LLM Apps** | System prompt templates, prompt builders, tool schemas, request-building code, few-shot files | None unless named in scope | `.env*`, config secrets, API keys, certs |

## Per-harness loading and audit rules

### Claude Code

- `CLAUDE.md` and `CLAUDE.local.md` load every session across directory levels.
  Follow relative imports only when they stay inside the project root.
- Skills under `.claude/skills/*/SKILL.md` load their frontmatter `name` and
  `description` on every turn, and load the body only when triggered. Check for
  descriptions over 1536 characters and files over 500 lines without
  progressive disclosure. Also check for `$` before a digit outside fenced code
  blocks, which the skill loader treats as an argument placeholder.
- Do not open `.claude/settings*.json` for secret values. When auditing prompt
  surfaces, inspect only instruction, rule, skill, command, and agent files.

### Codex CLI

- Codex walks directories for `AGENTS.md` and `AGENTS.override.md`. An
  `AGENTS.override.md` overrides sibling `AGENTS.md` instructions. Check both
  together for unintended shadowing or contradictions.
- User skills can live in `~/.agents/skills/` or `~/.codex/skills/`. Flag
  divergent duplicate copies of the same skill across those two directories.
- `~/.codex/rules/*.rules` holds command-approval rules rather than prose
  prompts. Do not treat syntax rules there as behavioral prose, but check for
  stale or overly broad policy conflicts against `AGENTS.md`.
- Never open `~/.codex/auth.json` or `[mcp_servers.*.env]` blocks in
  `~/.codex/config.toml`.

### Antigravity (agy)

- Antigravity discovers rules and skills hierarchically from the working
  directory up to the `.git` root across `GEMINI.md`, `AGENTS.md`, and
  `.agents/` (or `.agent/`, `_agents/`, `_agent/`), then merges `~/.gemini/config/`.
- **Hard size and budget limits:**
  - Each rule file has a 24,000-byte cap after expanding `@[label](path)`
    includes. Files over that cap truncate on line boundaries. Flag any rule
    file near or above 24 KB.
  - Global and `always_on` rules share a 20,000-token aggregate budget. Over
    that budget, Antigravity demotes rules from inline text to path pointers.
    Flag large `always_on` rules that belong in `model_decision` rules or
    on-demand skills.
- Check `rules.json`, `skills.json`, and `plugins.json` for broken paths or
  disabled items still referenced in prose.
- Check `hooks.json` entries that inject `systemMessage` or deprecated
  `ephemeralMessage` prompts on `SessionStart`, `PreInvocation`, or
  `PostInvocation`.

### T3 Code

- T3 Code orchestrates threads across multiple providers (`claudeAgent`,
  `codex`, `antigravity`, and linked remote environments). Audit shared
  workspace instructions (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, and cross-tool
  skills) for provider assumptions that break on another backend.
- Inspect `~/.t3/workflows/` and repository `workflows/` for orchestration
  prompts, subagent briefs, and model-selection instructions.
- When `~/.t3/` is explicitly in scope, inspect only non-secret model and
  routing keys in `userdata/settings.json` (such as `defaultModelSelection`,
  `fallbackModelSelection`, `reviewGuideModelSelection`, and
  `projectSettingsOverrides`). Never read `userdata/secrets/`, `service.env`,
  `userdata/clerk/`, or `server-runtime.json`.
- Check `~/.t3/userdata/providers/antigravity/*/config/` for drift against
  `~/.gemini/config/` when both are in scope.

## Cross-harness anti-patterns

Check for these whenever a repository or user setup serves more than one
harness:

| Pattern | Why it hurts | Fix |
|---|---|---|
| Duplicated `CLAUDE.md`, `AGENTS.md`, and `GEMINI.md` | Copies drift apart and contradict each other across harnesses | Keep one canonical `AGENTS.md` and import or reference it from harness-specific files |
| Harness-specific tool names in shared `AGENTS.md` or shared skills | A rule naming `Edit`, `run_command`, or `delegate_task` confuses harnesses with different tool names | State the intent or branch explicitly by harness only where tool contracts differ |
| Hardcoded provider model IDs in cross-harness skills | A Claude-only or OpenAI-only model string fails or misroutes on other providers | Express model choice by capability tier (fast, default, top reasoning) unless pinning one specific provider route |
| Skill frontmatter incompatible across loaders | Oversized descriptions, missing `name`, or `$` digit placeholders break one harness while passing another | Keep `name` lowercase hyphenated, `description` concise and intent-based, and move details to `references/` |
| Conflicting user-level rules across `~/.claude/`, `~/.codex/`, and `~/.gemini/config/` | The same repo behaves differently depending on which harness opens it | Point all harnesses to shared canonical rule files or document deliberate harness-only differences |

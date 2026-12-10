# Multi-Model Prompting Profiles

Use this reference in Step 0 and Step 4 to ground findings in the target
provider's current model behavior. Never claim a hard API error from memory.
Confirm exact parameter support against the repository's SDK version or current
provider docs before proposing an API-error fix.

## Shared traits of current frontier reasoning models

Across Claude, OpenAI GPT/Codex, and Google Gemini current generations, four
shifts make older prompt patterns harmful:

1. **Literal instruction following.** Models follow system prompts and rule
   files closely. All-caps pressure language (`CRITICAL`, `MUST`, `NEVER`)
   causes over-triggering and rigid behavior, while hedges (`try to`, `if
   possible`) cause skipped requirements.
2. **Native reasoning replaces prose scaffolds.** Built-in reasoning or
   thinking outperforms "think step by step" and `<scratchpad>` tags. Asking
   for hidden reasoning in output text wastes tokens and can trigger safety or
   reasoning-extraction refusals.
3. **Structured outputs replace parsing hacks.** Native schema enforcement
   beats assistant prefills, stop sequences, forced-tool JSON tricks, and regex
   retry loops.
4. **Prefix stability drives prompt caching.** Rewriting system prompts,
   reordering tools, or inserting timestamps above stable instructions breaks
   prefix caching on every major provider.

## Provider-specific controls and pitfalls

| Dimension | Anthropic (Claude) | OpenAI (GPT / Codex) | Google (Gemini / Antigravity) |
|---|---|---|---|
| **Reasoning control** | Adaptive thinking plus `effort` level. Avoid `budget_tokens` or `thinking: disabled` on current reasoning targets | `reasoning.effort` parameter (or Codex `model_reasoning_effort`). Avoid prose "think harder" rules | `thinkingConfig` (`thinkingLevel` or `thinkingBudget` per model generation). Avoid `<scratchpad>` prose |
| **Structured output** | Native structured outputs (`output_config.format`) and `strict: true` tool schemas. Assistant prefills and forced-tool JSON hacks error or degrade on newer models | Responses API `text.format` / `response_format` JSON schema and strict tool schemas. Drop regex JSON retry loops | `responseMimeType: "application/json"` with `responseSchema`. Drop manual JSON fences and retry loops |
| **Prompt caching** | Explicit cache breakpoints and TTLs. Stable ordering: tools, system, conversation. Mid-session edits invalidate cache and preserved thinking | Automatic prefix caching on stable leading prompts and tool definitions. Dynamic timestamps at top break prefix hits | Implicit and explicit context caching. Keep static instructions and tool schemas ahead of volatile turn data |
| **Output limits** | Thinking tokens count toward `max_tokens`. Undersized `max_tokens` truncates replies silently | Reasoning tokens count toward `max_output_tokens`. Undersized caps stop output before text completes | Thinking tokens share output budget when configured. Size output caps as backstops, not style clamps |
| **Delegation and verification** | Recent flagship models verify and delegate aggressively when nudged. Audit generic "double-check" rituals and standing fan-out mandates | Codex models execute long plans directly. Standing "delegate everything" or per-step planner rules add latency and split context | Antigravity models support native subagents and swarms. Use delegation for separable or isolated work, not trivial single-file edits |
| **Harness config nuances** | `CLAUDE.md`, `.claude/rules/`, `.claude/skills/`. Skill loader substitutes `$0`..`$9` outside code fences | `AGENTS.md`, `AGENTS.override.md`, `.agents/skills/`, `~/.codex/config.toml` | `GEMINI.md`, `AGENTS.md`, `.agents/rules/`, `.agents/skills/`. Rule files cap at 24 KB each and 20,000 tokens total |

## Re-baselining checklist on model upgrades

When auditing during a migration from an older model to a newer one:

1. **List every legacy workaround** tied to the retired model (refusal
   softeners, tool retry shims, verbosity clamps, anti-formatting bans, update
   suppressors). Treat each as a re-test candidate.
2. **Check parameter compatibility** for reasoning settings, `max_tokens` or
   `max_output_tokens`, tool choice, and structured outputs against the target
   provider's current docs.
3. **Re-calibrate behavioral knobs** rather than deleting them blindly. Re-tune
   delegation criteria, progress-update expectations on long tool runs, code
   ownership or minimal-diff scope rules, and concrete verification checks.
4. **Keep re-baselining additions** when the target model shows a documented
   shift. Examples include going quiet during long tool chains or under-calling
   tools. Mark additions with `add` only when the repository or transcripts show
   that issue.
5. **Audit multi-provider routes separately.** In T3 Code or multi-model apps,
   audit each route against its own model. Never assume one provider's rules fit
   every route.

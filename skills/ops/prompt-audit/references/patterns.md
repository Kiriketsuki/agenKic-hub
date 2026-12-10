# Prompt Audit Pattern Catalog

Work through all four groups during Step 4. Run the greppable signals across
the inventory rather than eyeballing. Match all-caps signals case-sensitively
(`MUST|NEVER|ALWAYS|CRITICAL|IMPORTANT`, `STEP [0-9]`, `OCR`) and other signals
case-insensitively.

## Group 1: Dated prompt text

### 1a. Pressure language and misleading hedges

Current reasoning models follow instructions literally. Inflated emphasis causes
over-triggering, rigid responses, and extra tool calls. Soft hedges ("try to",
"if possible") read as permission to skip requirements.

| Before (dated) | After (current models) |
|---|---|
| `CRITICAL: You MUST use this tool when...` | `Use this tool when...` |
| `IMPORTANT: NEVER do X` (repeated across prompt) | State the one or two real constraints plainly with the reason |
| `If in doubt, use [tool]` or `Default to [tool]` | Delete, or write `Use [tool] when it improves X` |
| `Be thorough. Do not be lazy. Do not stop early.` | Delete generic boosters. Keep only concrete recovery steps naming what to try before giving up |
| `Try to include a summary if possible` (when required) | `Include a summary.` |
| `You tend to over-X, so...` or `Do not be too verbose` | State the target behavior: `Match response length to the question.` |
| `Be extra cautious.` or `A demanding editor will read this.` | Name the real risk and action: `Deletes cannot be undone. Confirm the IDs first.` |

When you remove a generic thoroughness booster, add one note in the report (not
the diff). Raising reasoning effort on evals works better than shouting in
prose.

**Signals:** density of all-caps `MUST|NEVER|ALWAYS|CRITICAL|IMPORTANT`, `!!`,
emphasis without a "because", and `try to|if possible|ideally` on hard rules.
Also check `you (tend to|often|sometimes)`, `do not be too`, `(be|stay)
(extra|very) (careful|cautious)`, and `demanding (editor|reader|reviewer)`.

### 1b. Scaffolds replaced by native API or harness features

Swap these for the native API parameter or harness setting instead of rewriting
the prose. In coding-agent config files, remove or rewrite the prose scaffold.
Propose a frontmatter field (such as `model` or `effort`) only where the target
harness documents that field.

| Scaffold in prompt or request code | Replacement |
|---|---|
| "Think step by step", `<scratchpad>`, `<thinking>`, or `<brainstorm>` tags | Native reasoning or thinking controls (`effort`, `reasoning.effort`, `thinkingConfig`). On reasoning models, tag scaffolds double reasoning tokens |
| "Use the think tool to plan" or "plan before acting" | Delete. Current models plan unprompted, and extra planning prompts cause over-planning |
| Prose steering depth ("think harder", "think less", "do not overthink") | Set reasoning effort in config instead of prose |
| "Show your thinking" or required `reasoning` / `trace` JSON fields | Read native reasoning blocks via the API, or ask for a short user-facing summary of the answer |
| Assistant-turn prefill, stop sequences for JSON, regex extraction, retry-on-parse loops, "output ONLY valid JSON" | Native structured outputs (`output_config.format`, `response_format` JSON schema, `responseSchema`). Remove the parser and retry code on every path |
| "Summarize progress every N tool calls" and hard word caps (`at most N words`) | Delete and re-baseline. Use qualitative length guidance ("be concise") instead of numeric clamps |
| Inline lookup tables, point systems, and arithmetic rubrics | Move reference tables to files or tool results and run arithmetic in code |
| Legacy thinking budgets, deprecated sampling params, stale beta headers | Replace with the target provider's current parameter set (see `references/model-profiles.md`) |
| Forced tool choice used only to extract JSON (`tool_choice: any` or named tool) | Use native structured outputs for extraction, or `tool_choice: auto` with strict schemas and a plain prompt instruction |

**Signals:** `step[- ]by[- ]step`, `take a deep breath`, `<scratchpad>`,
`<thinking>`, `<brainstorm>`, `think (harder|less)`, `do not overthink`,
`stop_sequences` around JSON, `json.loads` in retry loops, `budget_tokens`,
`every [0-9]+ (tool calls|messages)`, `at most [0-9]+ (words|sentences)`.

### 1c. Over-specification

| Pattern | Why it is cruft now | Fix |
|---|---|---|
| `STEP 1: ... STEP 2: ...` choreography for judgment tasks | Prescriptive scripts underperform the model's own plan on open-ended work | State outcomes, constraints, and verification criteria. Keep numbered steps only when order is fragile |
| Long prohibition lists ("never X, avoid Y, do not Z") | Enumerating failures the model avoids can anchor it toward them | Keep prohibitions for live failures. Rewrite the rest as positive intent |
| Single gold-output example or stale few-shot block | Examples strongly freeze length, tone, and structure from older models | Use varied illustrative examples, keep format-pinning examples only when structure is strict, and delete judgment examples |
| Bullet walls for behavioral guidance | Flat bullets hide priority and split rules from reasons | Use tables or bullets for reference data and short prose with reasons for behavior |
| Padding ("be accurate, thorough, clear"), scattered repeats, and filler | Models treat every line as actionable signal and spend reasoning tokens reconciling duplicates | State each rule once in the right place and focus on real edge cases |
| Grader vocabulary ("the grader scores...", "hidden tests") | Draws attention to scoring mechanics instead of task requirements | State the real requirements directly without mentioning grading |
| Strategy coaching ("it is usually best to...") | Static heuristics often lose to the model's context-aware plan | Delete advice that does not change what is legal or what counts as done |

**Signals:** `STEP [0-9]` on open tasks, 3 or more consecutive `Do not|Never|Avoid`
lines, `do not hallucinate` (low-confidence test candidate), near-duplicate
rules across sections, `Remember,|Again,|As stated above`, `graded|hidden test`.

### 1d. Model and harness fossils

| Pattern | Why it is cruft now | Fix |
|---|---|---|
| Model-version workarounds and retired-model comments | Prompts collect mitigations from every past generation with no owner removing them | Trace each workaround to its model. If the provider retired that model, propose removal and re-test |
| Tool-use discouragement ("only use tools when strictly necessary") | Current models obey literally and answer from stale memory instead of using tools | Remove, or state clearly when connected tools or search beat memory |
| Standing delegation mandates ("fan out by default", "orchestrator never edits") | Forces subagent startup cost on trivial tasks that one loop finishes faster | Rewrite into criteria for when delegation pays (independent work, clean boundaries, isolated context) and when to work directly. Keep real tool-separation rules |
| Generic verification rituals ("double-check your work", "re-verify before replying") | Strong models already verify, so generic rituals add turns and cost without a check | Remove generic rituals. Keep named checks tied to real failure modes or written completion criteria |
| Visual-input scaffolding (mandatory OCR or crop pre-passes for readable images) | Current vision models read charts and screenshots directly | Remove prose pre-passes and re-test. Keep image tools for dense technical drawings |
| Migration-relative phrasing ("X now works differently", "no longer") | Diffs against an old prompt the model never saw create phantom alternatives | State the current rule as the only rule |
| Patch accretion (many narrow one-off incident conditionals) | A maze of narrow rules fails unpredictably between cases | Replace with the underlying principle and a concrete check |
| Unenforced prose rules violated across transcripts | Prose that nothing checks and nobody enforces carries no signal | Move enforceable rules into hooks, schemas, or allowlists. Delete dead rules |
| Identity stubs with no real context ("You are a helpful assistant") | Wastes the opening without defining audience, product, or quality bar | Flag when no task-specific context follows. Keep short role lines paired with real context |
| Update suppressors ("hold all findings", "do not narrate") | Written for chatty older models. Current models go silent during long tool runs | Remove and re-test, or state when the user needs brief progress updates |
| Anti-formatting rules ("never use bullets", "no headers") | Strips helpful structure on models that already format conservatively | Remove or state when structure helps the reader |
| Cadence reminders injected every few turns | Retention crutch for older models. Repeats inflate tokens and risk history edits | Remove cadence repeats. Keep turn-scoped notices only where measured |
| Unverified time, token, or spend limits stated in prose | Wrong limits cause premature wrap-up or skipped work | `flag`. Show the real limit from code if present. Otherwise ask the owner to verify or remove it |

**Signals:** retired model names (`claude-2`, `claude-3`, `gpt-3.5`, `gpt-4-0`,
`gemini-1.5`), `hold (all )?(findings|results)|do not narrate`, `OCR|crop|zoom`
in vision prompts, `never use (bullets|headers|bold)`, `reminder:` on a turn
cadence, `before|after [date]`, `now|no longer|instead of` on rules, `by default`
near `subagent|delegate`, `double-?check|re-?verify`, `you only have .* (minutes|tokens)`.

### 1e. Prohibition clusters

Audit a cluster of unconditional "never" or "must not" lines one line at a time.
Ask whether each line encodes a real business, safety, or policy constraint
with a clear reason. Keep real constraints and attach their reason. Replace
no-provenance style bans (such as old phrase blacklists) with one positive
statement of the desired voice.

Exception: concrete design anti-defaults (naming specific visual clichés to
avoid in UI work) are actionable where vague lines like "avoid a generic look"
fail. Propose turning vague lines into concrete patterns rather than deleting
specific visual rules.

### 1f. Output-shaping choreography

Fixed progress-update cadences, numeric word or bullet ceilings, and detail
clamps are parts of one pattern. Remove all limbs together and re-express the
goal as audience and outcome framing ("keep replies scannable and answer only
the question"). Keep genuinely strict schema or protocol formats as format
contracts rather than word counts.

## Group 2: Brittle skills, rules, and harness configs

| Pattern | Why it hurts | Fix |
|---|---|---|
| Verbose `SKILL.md` teaching general knowledge | Loads unnecessary tokens whenever activated | Apply Step 3 paragraph by paragraph and move deep tables into `references/` |
| Wrong degrees of freedom | Scripts over-constrain judgment calls. Vague prose under-constrains fragile commands | Match specificity to fragility: heuristics for open work, exact commands for fragile bridges |
| Recency trap | One session's rare stumble becomes a permanent rule taxing every future run | Keep rules that help recurring sessions. Drop one-off potholes |
| Blanket approval rules ("ask before any change affecting others") | Blocks routine reversible work or invites workarounds. "Just go ahead" does not reliably cancel it | `flag` sourced user gates, security controls, or app prompts with a narrower suggestion. `rewrite` unsourced agent rules to name exact destructive, irreversible, or shared-system actions with reasons, and note that hard gates belong in hooks or permissions |
| Volatile specifics (hardcoded paths, flags, version pins, harness claims) | Docs rot silently as code ships | Verify relative repo paths and defined flags by reading files without running commands. Contradicted facts are `High` confidence: `rewrite` or `remove`. List absolute, generated, or external paths as unchecked |
| Contradictory instructions within one file or across files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, rules, skills) | Models reconcile conflicts unpredictably and often pick the overly cautious rule | Quote both locations. Narrower directory or task overrides are not conflicts. Use `git blame` or code truth to identify the newer rule, else `flag`. Always `flag` if changing a prohibition, limit, approval gate, safety rule, or adding a command or network fetch |
| Antigravity rule-size and budget overruns | Rule files over 24 KB truncate on line boundaries. Always-on rules over 20,000 tokens demote to path pointers | Split oversized rules, move situational guidance to `model_decision` rules or skills, and cut duplicate text |
| Cross-harness drift | Shared repos duplicate `CLAUDE.md`, `AGENTS.md`, and `GEMINI.md` or leak one harness's tools into shared files | Single-source shared rules in `AGENTS.md`, import from harness files, and isolate harness-specific notes |
| Time-sensitive prose and history narratives | Dates, PR numbers, and incident stories rot and add zero behavioral authority | State the current rule plainly. Move obsolete notes out of active prompts |
| Trigger-phrase enumeration in skill descriptions | Long lists of near-synonymous phrases ride in every turn and generalize poorly | State clear categories of user intent plus the slash command |

**Signals:** `SKILL.md` over 500 lines, `description` over 1536 characters, `$`
before a digit outside code fences, and hardcoded paths or version pins. Also
check past-tense narratives, duplicate rule files across harnesses, `ask
(me|the user) (first|before)`, and `wait for .* approval`.

## Group 3: Tool descriptions

The rubric for tool descriptions is **precision and contract accuracy**, never
brevity. Under-description is the most common failure mode. Treat each tool
description as a man page. State what it does, when to use it, when not to use
it, what each parameter means, caveats, and what it omits.

| Pattern | Direction | Fix |
|---|---|---|
| Vague one-liners, undocumented parameters, missing when-not-to-use | Under-described (`add`) | Write 3 or more precise sentences matching actual implementation behavior |
| `CRITICAL: You MUST use this tool when...` | Over-steered (`rewrite`) | Use plain `Use this tool when...` |
| Worked examples, fake dialogue turns, embedded workflows in descriptions | Misplaced (`move`) | Move teaching material into skills or docs. Use expressive parameter names and enums |
| Scolding cross-references (`ALWAYS use X, NEVER use Y`) and behavior smuggling | Misplaced (`move` or `remove`) | Put preference for X inside X's contract, not scattered across rival tools |
| Tool names and prose tool lists duplicated in the system prompt | Duplicated (`remove`) | Remove shadow lists so toggling tools leaves no dangling references. Keep only when the prompt is the sole tool interface |
| Near-duplicate overlapping tools or 30+ always-loaded tools | Structural (`flag` or `rewrite`) | Merge overlapping tools or state clear boundaries in both descriptions. Defer rarely used tools behind tool search or on-demand loading |

Keep the trigger/behavior split clear. Routing text (such as a skill's
frontmatter `description`) may use calibrated urgency so skills trigger
reliably. Behavioral instructions in the body should explain plainly.

**Signals:** tool descriptions under 3 sentences, `MUST|ALWAYS|NEVER` inside
tool descriptions, multi-turn examples inside tool schemas, tool-name lists in
system prompts.

## Group 4: Request config and architecture

Audit these alongside prompt text whenever request-building code or subagent
rosters are in scope. Mark the group `not applicable` if neither is present.

- **API fossils**: deprecated parameters, retired model IDs, stale beta headers,
  or dead retry paths for removed error modes. Check
  [references/model-profiles.md](model-profiles.md) and the repository's own
  provider docs before claiming a hard error.
- **Mismatched reasoning and output limits**: disabling reasoning on models
  that require it, or setting manual thinking budgets on `effort`-based models.
  Also check low `max_tokens` caps where reasoning tokens share the output
  limit.
- **History-editing harnesses**: code that mutates the system prompt, edits the
  `tools` array mid-session, or deletes earlier reminder turns invalidates
  prompt caches and breaks preserved reasoning blocks. Move to append-only
  history and declare tools up front or through supported deferred-loading APIs.
- **Cache-hostile ordering**: timestamps, UUIDs, or per-user values placed
  above static system prompts or tool schemas. Put static content first and
  volatile fields at the end.
- **Misleading context countdowns**: showing a remaining-context countdown
  while compaction is active encourages premature wrap-up. Tell the model once
  that compaction is enabled. Reserve explicit budgets for supported task-budget
  controls sized from measured runs.
- **Deterministic logic wrapped in LLM calls**: count the model-call sites in
  every pipeline or workflow. Move deterministic routing, filtering, tallying,
  and formatting back into plain code. Keep LLM calls only for genuine judgment
  steps and safety checks.
- **Redundant specialist subagents**: inspect the subagent roster. Merge agents
  that share the same tools and near-identical prompts differing only in a
  filter or parameter. Flag domain-split specialists that need the same context
  and suggest one loop with skills instead. Keep splits required for permission
  boundaries, isolated parallel work, safety checks, or hidden graders.
- **Missing token and cost accounting**: check whether the app or harness logs
  per-call usage by token class (input, cached input, output, reasoning). If
  not, recommend adding accounting first so future edits stay measurable.

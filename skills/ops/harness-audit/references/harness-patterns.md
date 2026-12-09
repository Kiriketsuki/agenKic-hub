# Harness Audit Pattern Catalog

Work through Groups H1 to H4 alongside `prompt-audit` Group 4 (request config
and architecture). Report any overlapping finding once under the harness row
below. Signals are greppable starting points, not findings by themselves.

## Group H1: Guards the target model no longer needs

| Pattern | Assumption | Why it no longer holds | Fix |
|---|---|---|---|
| Read-before-edit gate on file tools (and tool docs warning calls fail without prior read) | The model edits blind | Current models judge when to read first. The gate forces extra precautionary reads. Keep staleness checks (file changed since read) as class 4 | `remove` where evals hold. Update tool docs to describe only real guards |
| Required todo, plan, or `think` tool, or checklists injected for open work | The model loses its plan | Current models plan in text or native reasoning. Forced planning tools add calls per step and go stale | `remove` unless a UI displays the task list. State the goal and done criteria instead |
| Context resets, session rotation, and fixed sprint re-planning loops | The model collapses as context grows | Each reset discards working state. Continuous compaction preserves context and fires only when needed | `rewrite` to one continuous session with compaction (`measure` cost if long prompts cost more) |
| Fixed code chain for open-ended work (multi-step LLM pipeline, per-section prompts joined in code, fixed intent router) | The model cannot sequence steps reliably | Current models sequence open work in one agent loop. Fixed chains remove adaptive judgment | `rewrite` toward one agent loop with goal, tools, and verification, replacing one step per hunk. Keep deterministic code steps, safety classifiers, permission boundaries, human gates, and regulated workflows |
| Per-step reviewer or advisor at or below the lead's model tier on single-context work | A second look improves every step | One strong model at the right effort matches a peer helper while avoiding double cost and false vetoes | `remove` per-step helper. Run a deterministic check or a single end-of-task grader instead. Never remove a written-policy safety reviewer (`flag` one with no written policy) |
| Domain-split specialist subagents (by team, product, or request type) with a router, sequential chains reading the same data, or user-conversation handoffs | One model cannot hold multiple domain procedures | One loop with on-demand skills and deferred tools handles broad domains without cold starts and lossy handoff summaries | `rewrite` one specialist per finding into a skill plus deferred tools and measure end-to-end. Keep subagents for measured context degradation, isolated parallel work, conflicting domain rules, or narrower security permissions |
| Every tool loaded every session, near-duplicate tools, large upfront pre-fetches, or per-edit pushed diagnostics | More upfront context means better capability | Unused schemas and pushed diagnostics inflate every turn and break caches. Overlapping tools cause tool-selection errors | Defer rarely used tools once schemas grow large (around 10K tokens), merge or clarify overlapping tools, and fetch just in time. Keep small class-4 facts |
| Many narrow single-action tools where one general tool (shell, code execution, query tool) fits | The model needs every action pre-built | Narrow tools block unanticipated actions and push extra round-trips through context | `flag` and propose a sandboxed general tool or programmatic tool calling for the owner to decide. Keep narrow tools that enforce security or UI contracts |

**Signals:** `readBefore|hasBeenRead|must.*read.*first`, `todo|task_list|think`
tools with "always call", `reset|rotate|new_session` near token counts, and
reviewer calls on every step. Also check 30+ always-loaded tools, per-section
prompts joined in code, and specialist routers by team or product.

## Group H2: Per-model settings (re-set, never remove wholesale)

For each setting, identify which model it targets and `re-set` it from the
target model's documented behavior. If no target guidance exists, report it as
`measure` without guessing a direction.

- **Delegation**: subagent nudges, fan-out rules, and spawn caps. Put hard
  spawn ceilings in code (`measure` cap value), not prose. Make sure child loops
  inherit the policy. Rewrite standing mandates into criteria for when
  delegation pays versus direct work. If code unconditionally spawns a subagent
  for every task, `rewrite` it so the lead calls the subagent as an optional
  tool.
- **Verification**: "verify your work" loops and bolt-on evaluator stages.
  Models that self-verify double the cost when nudged. Keep checks against
  written completion criteria, deterministic tests, and safety checks.
- **Progress updates**: update cadences and narration suppressors. Keep class-4
  facts (what the user can see and how output renders) on every model. Only
  `re-set` the cadence or style.
- **Autonomy**: "keep going" nudges and "report and stop" rules. Pair autonomy
  pushes with explicit stop conditions. Permission gates for destructive,
  irreversible, or shared-system actions are security boundaries. Keep them and
  `flag` overly broad gates that block routine reversible work.
- **Tool triggers and batching**: "run linter after every edit" or "call tools
  in parallel" reminders. Keep literal triggers only where the target needs
  them, and measure multi-call rates before adding batching nudges.

**Signals:** `subagent|delegate|spawn`, `verify|double-check` stages,
`every [0-9]+ tool calls|do not narrate`, `keep going|do not stop`,
`in parallel|batch` reminders.

## Group H3: Mechanics that break on newer models or harnesses

| Pattern | Mechanism | Fix |
|---|---|---|
| Stale turn, step, tool-call, or wall-clock caps, invisible run-ending limits, or short non-streaming request timeouts | Steps per task shift between models. Models cannot plan around hidden limits. Short timeouts cut long reasoning replies and retries restart them | Class 3: report caps and timeouts as `measure`. Log capped or timed-out runs as their own status. `rewrite` long calls to stream (`max_tokens` unchanged) and `flag` idle timers that ignore stream keepalives |
| `effort` or reasoning level carried over from another model, fixed globally across all routes, or toggled mid-conversation at the top level | Effort labels mean different compute across models. Top-level mid-session changes break prompt caches | Class 3: report as `measure` with cost per completed task across routes |
| Undersized `max_tokens` / `max_output_tokens` sized for non-reasoning models | Reasoning tokens share the output limit, so low caps truncate replies silently | Class 3: report as `measure` (count runs ending on `max_tokens`). Keep `max_tokens` as a backstop, not a length clamp |
| Thinking caps that strip partial reasoning or disabled thinking on reasoning-required targets | Stripping reasoning edits history and breaks caches. Disabled thinking or pinned budgets error on newer models | Replace rejected fields with the target provider's current effort parameter |
| Mid-session history edits (keep-tail slicing, spliced summaries with kept tail turns, mutated system prompts, mutated `tools` array, deleted reminders) | Breaks prompt caching across all providers and invalidates preserved reasoning blocks | `rewrite` to append-only history, server-side compaction or clean context handoff, and supported deferred tool loading |
| Remaining-context countdown shown while compaction is active | Causes premature wrap-up before compaction runs | `remove` the countdown and state once that compaction is enabled |
| Shown token budget without a resume path, or one undersized default covering all tasks | Models stop early or re-spawn duplicate subagents when a visible budget runs short | `re-set` to API minimum only if unenforced, below minimum, and unmeasured. Otherwise `measure` stop rates and `add` a resume path plus capped-run status |
| Harness reminders concatenated inside `tool_result` content or repeated on every tool result | Text inside tool results inherits untrusted tool trust and inflates every turn | `rewrite` to a separate system or turn-scoped notice without altering prior history |
| Forced re-extraction call (`tool_choice` forced inside a retry loop) after the model already acted | Wastes a full-context request and errors on targets that disallow forced tool choice with reasoning | `rewrite` to read the tool calls directly or use native structured outputs and delete the retry loop |
| Fire-then-poll long-running tools, or tool docs promising notifications the harness never sends | Models burn turns polling or stop early waiting for a notification that never arrives | `rewrite` to a real blocking wait or completion tool, and fix inaccurate tool docs |
| Guard denial messages claiming human approval is available with nobody present, or over-broadly banning allowed alternative routes | Models stall waiting for approval or store overly broad bans in persistent memory | `rewrite` wording to state exactly what failed and why, mentioning approval only when a human can approve in time. Never weaken the guard itself |
| Prompt-only security guardrails (reachable secrets, prompt-only injection defense, un-gated dangerous actions) | Higher model capability makes behavioral-only security unsafe | `add` structural boundaries (vault/proxy, sandbox, hook, or permission gate) while keeping the behavioral layer. Report by `file:line` without quoting secrets |

**Signals:** `max_turns|max_steps|max_iterations`, `timeout` in client or proxy
configs, global `effort` or `max_tokens`, and `budget_tokens|"disabled"`. Also
check `tokens left|remaining|context_window` in prompts,
`messages.splice|messages\[-[0-9]+:\]`, string concat into `tool_result`,
`tool_choice` in retry loops, `sleep|poll` in tool wrappers, notification
promises in tool docs, and denial strings mentioning approval.

## Group H4: Model-independent harness defects

| Pattern | Mechanism | Fix |
|---|---|---|
| Cache-breaking habits (timestamps or UUIDs in system prompts, unsorted tool maps, short cache TTLs, mid-conversation model swaps) | Invalidates the cached prefix and re-bills input tokens on every turn | Put volatile data after static prefixes, sort tool schemas deterministically, align TTL with turn gaps, and run alternate models as separate subagents |
| Silent truncation of tool outputs or policy files, fixed-string errors, or failures disguised as success | Model acts on incomplete data, repeats failing calls, or misses errors | `add` explicit truncation markers with paging paths, return actionable error text with error flags, and surface empty searches or rate limits clearly |
| Per-line formatting bloat in large tool results (repeated absolute paths, ANSI color codes, progress bars, noisy prefixes) | Re-sent and billed on every subsequent turn | `rewrite` result formatters to strip noise while preserving fields tasks depend on |
| Tools described only in prose and parsed from text (XML/YAML/JSON regex) | Schema errors break silently and invite parse-retry loops | `rewrite` to native structured tool definitions and delete text parsers once unused |
| Compaction trigger below platform default or barely above the fixed request prefix | Fires extra summarization calls prematurely and drops working state every few turns | `re-set` unmeasured sub-default triggers to the default (remove hardcoded overrides when the API defaults). If at or above default, `measure` compactions per task and shrink the fixed prefix |
| Loop accepting empty `end_turn` replies with no text and no tool call | Task ends as done with no output | Fix recurring per-step injected text first, then `add` an empty-reply guard that keeps empty turns out of history and logs them as `empty_reply` |
| Contradiction between what the prompt or tool docs promise and what harness code actually does | Model plans around false claims (interrupts, waits, limits, retries) | `rewrite` text to match code or `add` explicit event messages. `flag` any ban that code fails to enforce |
| Non-idempotent session-start or resume code (appending to notes/memory, overwriting edited files, creating duplicate branches/issues, re-injecting existing context) | Runs on resume or post-compaction duplicate data or clobber newer work | `rewrite` startup steps to check before appending, key artifacts by session/task ID, or run only on fresh startup |

**Signals:** `datetime|uuid|now\(\)` in system prompts, unordered tool maps,
slice or `truncate` without markers, `except|catch` returning normal text, and
ANSI escape codes (`\x1b\[`) in tool output. Also check `<tool_call` or
`json.loads` parsing reply text, hardcoded low compaction thresholds, loops
exiting on empty text, and startup hooks running `>>`, `tee -a`, `appendFile`,
`git checkout -b`, or `gh issue create`.

## Worth adding (propose only when applicable)

### Broken-environment report tool (unattended harnesses only)

Propose this as a `Medium` `add` finding (behavioral hunk) only for unattended
harnesses (evals, batch runners, background agents) that lack one. Add one tool
for reporting broken tasks or environments. Its description instructs the agent
to name what failed without secrets or raw file contents. Route reports to a
human inbox with deduplication, and return a fixed acknowledgment stating
nobody will reply during the run.

### Date or elapsed-time clock (date-bound or latency-targeted runs only)

Propose each as a `Medium` `add` finding (behavioral hunk) only when needed:

- **Date-dependent tasks**: return derived date facts from the relevant tool.
  Otherwise pass today's date once in the first user message instead of
  mutating the system prompt.
- **Latency-targeted long runs**: apply this when the repo or request sets a
  latency target on multi-turn or multi-agent runs. Pass elapsed seconds from a
  shared start time on every request without editing earlier history. If a
  whole-task time budget exists, show it alongside elapsed time and keep the
  harness's hard timeout intact.

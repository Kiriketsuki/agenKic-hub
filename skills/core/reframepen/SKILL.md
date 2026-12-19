---
name: reframepen
description: "Combine reframing, coordinator direction selection, and prompt sharpening in one pass before dispatching or steering child threads. Use when the user invokes /reframepen, or proactively when an Owner, Orch, or parent coordinator triages GitHub issues, drafts child briefs, or redirects active build, fix, or review threads."
user-invocable: true
argument-hint: "[dispatch | steer | batch] <issue, topic, or child prompt>"
attribution: "Combines and adapts reframe and sharpen from pstack by Lauren Tan (https://github.com/cursor/plugins/tree/main/pstack), MIT licence."
---

# Reframepen

Turn raw user requests, vague GitHub issues, or drifting worker threads into sharp, committed child briefs in three ordered stages. First, reframe the problem from primary evidence using exact technical terms. Next, commit to one direction as the coordinator. Finally, sharpen that chosen direction into a deep, testable prompt with an un-fakeable outside check.

## When to trigger

Coordinators (`Owner`, `Orch`, or any parent orchestrator) trigger this skill autonomously in three situations:

1. **`dispatch` (default for a new child)**: Before generating `--task` and `--done` for a non-trivial `Build`, `Fix`, `Test`, `Review`, `Diagnose`, `Plan`, or `Orch` thread.
2. **`steer` (redirecting a running child)**: When an active worker misses a root cause, patches symptoms with sleeps or hacks, or drifts away from the goal.
3. **`batch` (issue fan-out)**: When the user hands a list of GitHub issues or backlog items to triage and fan out across child threads.

Users can also invoke `/reframepen` directly to run all three stages before editing or delegating work.

## When NOT to use it

- **Trivial Small chores**: Skip `reframepen` for typo fixes, dependency pin bumps, lockfile refreshes, or straightforward mechanical renames.
- **Leaf worker execution**: `Build`, `Fix`, `Test`, `Review`, and `Diagnose` workers execute the sharpened brief they already received. Do not re-reframe your parent's settled direction. If you hit a false premise, report that finding up to your parent instead of looping.
- **No silent scope expansion**: Add verification, raw-source reads, and invariant guards inside the chosen deliverable as **depth**. Reject new features or unrelated cleanups as **scope** (log them as follow-up issues instead).

## Stage 1. Reframe from primary material

Start from raw primary inputs, never a second-hand summary. Read the raw GitHub issue body and comments, failing CI logs, git history, or target source files first.

1. **Disambiguate when ambiguous**: If the symptom matches multiple problem shapes, list 2 to 3 candidates first. Give the naming term and discriminating sign for each candidate.
2. **Name the expert terms**: List 4 to 8 high-impact ranked terms (`8 to 12` when a human runs `/reframepen` interactively). For each term, give:
   - the term and its meaning in one or two plain sentences
   - the part of the issue, log, or code that it names
   - a grounded anchor (verified external citation or exact local file, symbol, or RFC/standard)
   - what asking for that concept unlocks in execution
3. **Borrow from neighbouring fields**: Pick 1 to 2 adjacent domains that solved the same problem shape under different names. Note what carries over and where the analogy breaks.
4. **Surface omitted blind spots**: List edge cases, failure modes, or invariants the original description missed.

Citation rule: check any external link with your web fetch or search tool before citing it. Drop unverified URLs, and ground terms in local files or standards instead. Never cite links from memory.

## Stage 2. Decide direction (Coordinator gate)

An `Owner` or `Orch` never forwards five open guesses to a child. Commit cleanly before sharpening:

1. **Pick one winning direction**: Select the primary hypothesis or architectural path from Stage 1 using coordinator authority.
2. **Explain why and record rejected paths**: State in 1 to 2 sentences why that direction fits the code. Name rejected alternatives explicitly so the child does not wander back into them.
3. **Escalate only unsettleable calls**: Escalate to the user only when Stage 1 reveals a product call, taste call, secret, or irreversible risk that experiments cannot settle. When the user is away, take and log the recommended option.
4. **Choose the role and mode**: Pick `Build`, `Fix`, `Test`, `Review`, `Diagnose`, `Plan`, or `Orch`, and pick `dispatch` or `steer`.

## Stage 3. Sharpen the chosen direction

Rewrite the chosen direction so the child works deeply without widening scope. Answer these four questions strictly for the direction picked in Stage 2:

1. **Top-specialist move**: What would a top specialist in this domain verify or guard that the raw issue omitted?
2. **Rawest starting material**: Which primary files, failing traces, schemas, or logs must the child read first instead of trusting summaries or READMEs?
3. **Specific methods and tools**: Which concrete tools, bisect steps, reproducers, or invariants apply? Prototype experiment-settleable micro-choices rather than guessing. When available, run heavy test or build commands under `HEAVY_MAX_LOAD=20 ${AGENT_GOVERNOR:-$HOME/.local/share/agent-governor/heavy.sh} <cmd>`.
4. **Un-fakeable outside check**: Which concrete test run, stress loop, invariant check, reference comparison, or CI gate proves the work succeeded?

Write the final child brief in STE `flavored` prose matching your mode:

- In **`dispatch` mode**, output concise Stage 1 to 3 notes plus ready-to-paste `--task` and `--done` blocks for `t3-seed-prompt` (`seed.mjs`) or a subagent brief. Include the chosen direction, explicitly rejected detours, exact primary starting files, methods, and depth guards inside `--task`, and put the Stage 3 outside check inside `--done`.
- In **`steer` mode**, output one compact redirect message. Name the reframed root cause, what to stop, what to inspect next, and the concrete outside check.
- In **`batch` mode**, repeat Stages 1 through 3 per non-trivial issue. Launch each child via `t3-seed-prompt` and `t3_thread_launch` with its canonical `--slug`, then summarize its chosen direction in one line.

See [reference/examples.md](reference/examples.md) for worked `dispatch` and `steer` outputs.

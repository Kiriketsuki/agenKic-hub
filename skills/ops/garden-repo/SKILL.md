---
name: garden-repo
description: "Run one bounded codebase gardening pass on any repository, PR, or path when explicitly invoked (/garden-repo): find recurring weeds, replace them with mechanical rules so they cannot return, prove red-green failure on past patterns, and open one small draft PR per weed. Not for feature work, speculative style refactors, or background sweeps."
disable-model-invocation: true
user-invocable: true
argument-hint: "[--pr <num> | --path <dir> | --local-only]"
license: "MIT"
---

# Garden Repo

Run one bounded maintenance pass to catch recurring mistakes and turn each one into a mechanical check so it stays fixed. Never run this skill automatically in the background, and never mix feature work or speculative cleanups into a gardening pass.

## Anti-jobs

- Never use `garden-repo` for feature development, architectural overhauls, or cosmetic formatting sweeps.
- Never run unapproved background passes outside an explicit `/garden-repo` request.

## Guardrails

1. **Check for a clean tree first**: Inspect `git status` and unpushed local commits before editing anything. Stop immediately rather than modifying dirty files or unpushed user work.
2. **Bound the lookback**: Inspect the last 30 days of git history or last 15 merged PRs by default, or only the named PR or path when passed.
3. **Cap weeds per pass**: Fix at most **1 to 3 weeds per pass**, ranked by recurrence multiplied by blast radius. When a weed needs a broad multi-file sweep, leave it untouched and list it under **Deferred**.
4. **Keep diffs minimal**: Change only what enforces the selected rule. Avoid framework churn, and never self-merge a gardening PR.

## Pass structure

### Step 1. Scout (read-only)

Inspect recent git commits, merged PRs, lint and type configs, and agent-facing prose (`AGENTS.md`, `CLAUDE.md`, rule files) for five concrete weed classes:

- **Repeated mistakes**: The same bug class fixed multiple times across recent commits or PRs.
- **Creeping suppressions**: Growing inline bypasses such as `eslint-disable`, `@ts-ignore`, `# noqa`, or `#[allow(...)]`.
- **Broken comment hygiene**: Comments that merely restate code, or comments documenting a constraint that tooling should enforce.
- **Automatable prose rules**: Instructions inside agent docs that can become a deterministic script, type, or lint check instead.
- **Duplicated fixes**: Copied helper logic or repeated inline workarounds guarding the same invariant.

**Quiet exit**: If nothing clears the recurrence bar, stop without opening branches or PRs and report that finding in one line.

### Step 2. Pull and lock in (strict hierarchy)

Enforce each selected weed at the highest level in this hierarchy that works:

1. **Architecture or API boundary**: Make invalid states unrepresentable by design or single shared entry point.
2. **Types**: Catch mismatches at compile time or schema validation.
3. **Lint rule**: Add or tighten a rule whose error message explicitly names the required fix.
4. **Automated test**: Add a targeted regression or invariant test.
5. **Docs or prose**: Use only as a last resort for genuine human judgment calls.

Remove comments that merely restate code and delete redundant prose lines once the mechanical rule enforces them.

### Step 3. Prove it works (red-green)

1. Run the repository's real lint, typecheck, and test commands.
2. Verify empirically that each new rule catches the historical mistake: confirm it fails against the prior pattern or commit, and passes after the fix.
3. Keep verification proportionate. Prefer fast deterministic checks. Build a tiny targeted formal model only for a concurrency, retry, or state-machine bug, and never claim it proves the spec.

### Step 4. Deliver

- **Default**: Open one small, focused **draft PR per weed**.
- **Fallback or `--local-only`**: Create one clean local branch and commit per weed when the repository has no remote or PR tooling, or when the user passes `--local-only`.
- Never combine unrelated weeds inside a single PR, and never merge your own gardening PRs.

## Final report contract

Report either a single line confirming zero recurring weeds found, or both sections below:

```markdown
| Weed pulled | Past evidence (commit/PR) | Rule added (level) | Red-green proof | Draft PR / branch |
|:---|:---|:---|:---|:---|
| <short name> | <commit/PR refs> | <rule> (<hierarchy level>) | <fail before -> pass after command> | <PR link or branch> |

**Deferred:**
- <larger weed left untouched and why it exceeded the per-pass cap>
```

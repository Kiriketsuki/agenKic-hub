# Feature: Circle Tree Search

## Overview

**User Story**: As a coordinator (`Owner` or `Orch`), I want adaptive 3-wide Circle search with deterministic narrowing and fast local `kioku` SQLite recall so that hard review and fix loops converge on minimal surgical fixes without repeating refuted assumptions.

**Problem**: Circle currently retries one spoke at a time with linear postmortem handoffs, offers no deterministic hunk minimization or triple-failure bisection step, and lacks structured fast recall of prior dead ends and refuted assumptions from `kioku`.

**Out of Scope**: External vector databases or background ML daemons, speculative local embeddings before `kioku-recall` proves a recall gap, recursive multi-level 3x3 fan-out, automatic git pushes to the private `kioku` remote, and UI or network services.

---

## Success Condition

> This feature is complete when coordinators run adaptive 3-wide Circle search with `bisect-hunks.py` narrowing, `kioku brief` returns structured SQLite recall in under 5 ms, and all tests pass in CI.

---

## Open Questions

| # | Question | Raised By | Resolved |
|:--|:---------|:----------|:---------|
| 1 | None. All design choices were resolved during brainstorm and spec confirmation. | Coordinator | [x] |

---

## Scope

### Must-Have
- **Compact Circle prompt**: Keep the first ` ```text ` block in `skills/ops/circle-rule/SKILL.md` at or below 32 lines for `skills/ops/t3-seed-prompt/seed.mjs`, trigger adaptive 3-wide fan-out on trip or hard flags, and reference the coordinator playbook.
- **Coordinator search-tree playbook**: Add `skills/ops/circle-rule/reference/search-tree.md` and one cross-link in `skills/council/parallel-fix/SKILL.md` defining pre-spoke `kioku brief`, Spoke 0 fast path (3 rounds), orthogonal 3-wide beam (three distinct `A` through `F` axes breaking `H0`, 2-round probe budget, isolated worktree threads), lexicographic comparator `(failing_checks_remaining ASC, open_non_nit_findings ASC, reopened_findings ASC, diff_lines ASC)`, narrowing branch (`ddmin`) versus triple-failure bisection (`git bisect` or hypothesis bisection), hard 6-spoke cap, and independent-judge `kioku observe` closure.
- **Stdlib hunk bisector**: Add pure Python 3.11 stdlib `tools/circle/bisect-hunks.py` operating inside an isolated detached worktree with baseline-fail and candidate-pass preflight checks, `--runs`, `--timeout`, `--out`, and structured JSON summary output.
- **kioku SQLite recall layer**: Extend `tools/kioku/` schemas with optional `axis` (`A` through `F` or empty string) and `assumption` on `attempt.add`, bump `STATE_VERSION` from `"3"` to `"4"` for clean rebuilds, add an indexed `attempt_files(attempt_id, path)` table, index `assumption`, `missed`, and `fixed` in `records_fts`, support `--axis` and `--assumption` on `kioku predict`, and serve sub-5 ms `<= 25`-line digests via `kioku brief` with fail-open handling.

### Should-Have
- **Flaky-test guard**: Support `--runs 2` in `tools/circle/bisect-hunks.py` so noisy verification commands do not corrupt delta debugging.
- **Legacy migration safety test**: Verify existing `STATE_VERSION` `"3"` `kioku.db` databases and legacy `events.jsonl` lines lacking `axis` and `assumption` rebuild cleanly to `STATE_VERSION` `"4"` with zero anomalies.

### Nice-to-Have
- **Evidence-gated local SQLite vectors**: Add an optional derived `record_vectors` BLOB table inside `kioku.db` (local ONNX or Ollama with Reciprocal Rank Fusion and fail-open fallback to FTS5) only if `kioku-recall` on user-authored `eval/failure-queries.json` shows lexical plus file-overlap `recall@5` misses paraphrased failures.

---

## Technical Plan

**Affected Components**:
- `skills/ops/circle-rule/SKILL.md`, `skills/ops/circle-rule/reference/search-tree.md`, `skills/council/parallel-fix/SKILL.md`, `skills/ops/t3-seed-prompt/tests/seed.test.sh`
- `tools/circle/bisect-hunks.py`, `tools/circle/tests/`
- `tools/kioku/schemas/gen_schemas.py`, `tools/kioku/schemas/*.schema.json`
- `tools/kioku/lib/kioku/fold.py`, `tools/kioku/lib/kioku/index.py`, `tools/kioku/lib/kioku/cli.py`, `tools/kioku/tests/`

**Data Model Changes**:
- `tools/kioku/schemas/gen_schemas.py`: Add optional `axis` (enum `["A", "B", "C", "D", "E", "F", ""]`) and optional `assumption` (string) to `attempt.add` so historical `events*.jsonl` segments stay schema-valid.
- `tools/kioku/lib/kioku/index.py`: Bump `STATE_VERSION` from `"3"` to `"4"` so `kioku.db` rebuilds automatically on first open.
- `attempts` table: Add `axis TEXT NOT NULL DEFAULT ''` and `assumption TEXT NOT NULL DEFAULT ''`.
- `attempt_files` table: Add `CREATE TABLE attempt_files (attempt_id TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY (attempt_id, path))` with `CREATE INDEX attempt_files_path ON attempt_files (path)`.
- `records_fts`: Expand indexed `attempts` text on problem rows to include attempt `assumption`, `missed`, and `fixed` tokens alongside `what`.

**API Contracts** (CLI and data interfaces):
- `kioku predict <problem-id> --what "..." [--files a,b] [--predicted "..."] [--axis A..F] [--assumption "..."]`: Appends `attempt.add` with optional Circle axis and shared assumption fields.
- `kioku brief [--files a.py,b.py] [--query "timeout lock"] [--failed-only] [--limit 5]`: Combines exact or prefix `attempt_files` overlap with `bm25(records_fts)` and prints a compact `<= 25`-line digest of matching problem IDs, already-tried axes, refuted assumptions, `missed` outcomes, and verified `fixed` outcomes. Fails open to exit `0` with a short `stderr` note when `KIOKU_DIR` is missing or locked.
- `python3 tools/circle/bisect-hunks.py --base <ref> --candidate <ref> --cmd "<shell verify cmd>" [--runs 1] [--timeout 120] [--out <patch-file>]`: Prints JSON summary (`total_hunks`, `kept_hunks`, `dropped_hunks`, `cmd_runs`, `verified_minimal`, `patch_path`) and writes the minimal unified diff.
- Coordinator status format: Keep `Circle: spoke N/6 ...` for single-spoke loops and emit `Circle: beam <range>/6 (probe <r>/2) · tried: <axes> · best: <winner>` during 3-wide probes.

**Dependencies**: Python 3.11 or newer stdlib, SQLite with FTS5 enabled, `git`, and Node.js 18 or newer for `skills/ops/t3-seed-prompt/seed.mjs`. Zero third-party runtime packages.

**Risks**:
| Risk | Likelihood | Mitigation |
|:-----|:-----------|:-----------|
| Token or quota blowup from parallel fan-out | Med | Enforce hard 6-spoke cap, 2-round probe budget on beams, and forbid recursive 3-wide fan-out inside child probes |
| Flaky test suite misleads `ddmin` | Med | Verify base fails and candidate passes in preflight, support `--runs 2`, and abort non-zero without editing candidate branch |
| Broken subset patches or dirty worktree | Low | Run `ddmin` strictly in a temporary detached worktree removed in `finally`, treating `git apply --check` failure as subset fail |
| Missing, unreadable, or locked `KIOKU_DIR` | Low | Print one short diagnostic line to `stderr` and exit `0` from `kioku brief` so Circle loops never block |
| Self-judged observations or unclosed attempts | Med | Keep `gate.py` refusal when `judge == author` or evidence is empty, and require `kioku observe` before settling child probes |

---

## Acceptance Scenarios

```gherkin
Feature: Circle Tree Search
  As a coordinator
  I want adaptive 3-wide Circle search with deterministic narrowing and local kioku recall
  So that hard loops converge on minimal fixes without repeating refuted assumptions

  Background:
    Given an active coordinator managing a task repository
    And a local kioku store initialized at KIOKU_DIR

  Rule: Adaptive branching and seed prompt budget

    Scenario: Routine task converges on Spoke 0 without fan-out
      Given a routine fix task with no hard flag
      And pre-spoke kioku brief finds no blocking dead ends
      When the coordinator launches Spoke 0 with a 3-round budget
      And reviewer findings shrink to zero within two rounds
      Then the coordinator does not launch a 3-wide beam
      And the first text fence in circle-rule SKILL.md stays at or below 32 lines

    Scenario: Hard or tripped task fans out across three orthogonal axes with 6-spoke cap
      Given Spoke 0 trips at verdict 3 with shared assumption H0
      When the coordinator launches the adaptive 3-wide beam
      Then three parallel worktree threads start on distinct axes from A through F that break H0
      And each beam probe runs under a maximum 2-round budget
      And total spokes for the task never exceed 6

  Rule: Deterministic patch narrowing via ddmin

    Scenario: Multi-hunk winner narrows to minimal surgical diff
      Given a candidate branch has 13 git hunks over base where 12 hunks are unrelated noise
      When tools/circle/bisect-hunks.py runs with a deterministic verify command
      Then base fails and candidate passes preflight inside an isolated temporary worktree
      And ddmin isolates the 1 essential hunk in at most 6 command runs
      And the temporary worktree is removed on exit

    Scenario: Preflight aborts cleanly when baseline passes or candidate fails
      Given a base ref where the verification command already passes or a candidate ref where it fails
      When tools/circle/bisect-hunks.py runs preflight checks
      Then the script exits non-zero before bisecting any hunks
      And leaves the repository working tree and temporary worktree directory clean

    Scenario: Co-dependent hunks stay intact after narrowing
      Given two diff hunks that must both be applied for the verification command to pass
      When tools/circle/bisect-hunks.py completes ddmin
      Then the output patch retains both required hunks with verified_minimal set to true

  Rule: Fault bisection on triple beam failure

    Scenario: All three beam probes fail verification
      Given Spoke 0 and all three orthogonal beam probes fail verification
      When the coordinator inspects the three probe postmortems
      Then the coordinator extracts the intersection of refuted assumptions
      And launches one Diagnose bisection pass instead of another blind 3-wide fan-out
      And spends at most 2 remaining follow-up spokes within the 6-spoke cap

    Scenario Outline: Lexicographic fitness comparator selects best candidate
      Given probe outcomes with <failing> failing checks, <open> open findings, <reopens> reopens, and <lines> diff lines
      When candidates are sorted by the Circle beam comparator
      Then rank order prioritizes <rank_key> before tie-breakers

      Examples:
        | failing | open | reopens | lines | rank_key                  |
        | 0       | 2    | 1       | 80    | failing_checks_remaining  |
        | 0       | 0    | 1       | 90    | open_non_nit_findings     |
        | 0       | 0    | 0       | 12    | diff_lines                |

  Rule: Local kioku SQLite recall and observation closure

    Scenario: kioku brief returns structured recall and logs independent judgment
      Given prior attempts in kioku.db on target.py with axis B and a refuted assumption
      When the coordinator runs kioku brief --files target.py --query "timeout"
      Then the median warm query takes under 5 ms using SQLite FTS5 and attempt_files
      And the digest fits within 25 lines
      And legacy events without axis or assumption migrate cleanly to STATE_VERSION 4
      And kioku observe requires a judge distinct from author

    Scenario: kioku brief fails open when store is missing or locked
      Given KIOKU_DIR points to a nonexistent path
      When the coordinator runs kioku brief --query "timeout"
      Then the command prints a short diagnostic message to stderr and exits 0
```

---

## Task Breakdown

| ID | Task | Priority | Dependencies | Status |
|:---|:-----|:---------|:-------------|:-------|
| T1 | Update `skills/ops/circle-rule/SKILL.md` (32-line compact block), add `skills/ops/circle-rule/reference/search-tree.md`, cross-link `skills/council/parallel-fix/SKILL.md`, and add line-budget test in `skills/ops/t3-seed-prompt/tests/seed.test.sh` | High | None | complete |
| T2 | Implement stdlib `tools/circle/bisect-hunks.py` (`ddmin`, preflight, isolated worktree, `--runs`, JSON summary) and temp-repo pytest suite | High | None | complete |
| T3 | Extend `tools/kioku/` schemas (`axis`, `assumption`), SQLite `STATE_VERSION` `"4"` (`attempt_files` + expanded `records_fts`), `kioku predict`, sub-5 ms `kioku brief`, and pytest plus concurrency checks | High | None | complete |
| T4 | Wire exact `kioku` and `bisect-hunks.py` invocations into `skills/ops/circle-rule/reference/search-tree.md` and run the full verification suite | Med | T1, T2, T3 | complete |
| T5 | Wait for user-authored queries in `eval/failure-queries.json` in `~/dev/Personal/kioku` and run `kioku-recall` to measure whether local SQLite vectors add recall value | Low | T3 | pending |

---

## Exit Criteria

- [x] All Must-Have Gherkin scenarios pass in CI (`tools/kioku/tests`, `tools/circle` tests, `skills/ops/t3-seed-prompt/tests/seed.test.sh`, and concurrency stress test).
- [x] Existing `kioku` commands and `t3-seed-prompt` output show zero regressions.
- [x] Legacy `events*.jsonl` test fixtures rebuild to `STATE_VERSION` `"4"` with zero anomalies.
- [x] The median warm SQLite query for `kioku brief` takes under 5 ms across 1,000 attempts. This excludes CLI startup.
- [x] The embedded `circle-rule` block stays at or below 32 lines.

---

## References

- Related specs: N/A
- Related files: [circle-rule/SKILL.md](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/ops/circle-rule/SKILL.md), [parallel-fix/SKILL.md](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/council/parallel-fix/SKILL.md), [t3-seed-prompt/seed.mjs](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/ops/t3-seed-prompt/seed.mjs), [tools/kioku/README.md](https://github.com/Kiriketsuki/agenKic-hub/blob/main/tools/kioku/README.md), [docs/tools/kioku.md](../../tools/kioku.md)
- Tickets: `agenKic-hub#167`

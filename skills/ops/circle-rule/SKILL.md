---
name: circle-rule
description: >-
  Apply when an Owner, Orch, or child enters a review and fix loop, or when
  a parent checks a child's loop. Use reviewer verdicts and fix pushes to
  track findings, decide when to stop a spoke, and hand off a fresh attempt.
---

```text
CIRCLE RULE (6 spokes total, including Spoke 0). Read reference/search-tree.md in the circle-rule skill.
Before each spoke, run kioku brief. Record the premise and expected checks with kioku predict.
Start routine work on Spoke 0 alone. Allow at most 3 rounds.
ROUND = one reviewer verdict plus one fix push. Track finding IDs across verdicts.
CONVERGING = fewer open findings each round, no reopens, more closures than new findings.
Finish if only nits remain and the count shrinks.
TRIP if verdict 3 still has open findings without shrinkage, or a finding reopens twice.
Stop pushes on trip or budget exhaustion. Preserve the branch and report to the parent.
Write five lines: attempts, shared assumption H0, evidence, next axis, new direction.
Post "Circle: spoke 1/6 (round 2/3) · tried: A premise · open findings 7→5".
On trip or hard flags (known dead end or conflicting evidence), only the coordinator launches a 3-wide beam.
Use isolated worktree threads. Each probe breaks H0 on a distinct axis and gets at most 2 rounds. Never recurse.
A premise · B architecture · C scope · D tool or model · E order of work · F source of truth.
Rank probes per the playbook. Narrow a passing patch. If all three fail, run one Diagnose bisection.
An independent judge records evidence with kioku observe before each probe settles.
PARENT WATCH: read messages and recentRuns. Check repeated IDs, stalled counts and pushes past budget.
Stop a looping child. The parent settles the dead child. Relaunch within budget with only the goal, postmortems and a fresh axis.
Escalate after six failures or earlier if evidence disproves the goal. Include postmortems and the best result.
If the user sleeps, leave the best draft unmerged, park the rest and flag "NEEDS YOU: Circle exhausted".
```

## Checking a loop

Post a `Circle:` status line during the review/fix loop. As parent, read the
child's latest messages and `recentRuns` with `t3_thread_read`. Match each
reviewer verdict to its reviewed commit and findings, then identify the
subsequent fix push for that set. Compare open finding IDs across verdicts
to identify closures, new findings, and reopens. Check for the trip at the
third verdict before another fix push. Apply the parent watch rules above
when the evidence calls for intervention.

T3 exposes runs and messages, but no review/fix round event. A run can
contain several actions or no review activity. Use rising `runCount` or a
missing `Circle:` line as a cue to inspect the reviews and commits. A
run-count hook cannot reliably enforce the round limit.

## Structured Sirke records

Record Circle search loops natively in Kioku with `kioku sirke` (`open`,
`verdict`, `spoke`, `compare`, `decide`, `escalate`, `show`, `list`). Kioku
stores Sirke events in `$KIOKU_DIR/events*.jsonl` and indexes them in
`kioku.db`. It enforces distinct axes per parent, depth, and record kind,
non-empty evidence, and independent judges on linked SIM attempts. Migrate
legacy JSONL logs with `kioku sirke import-circle <records-dir>`.

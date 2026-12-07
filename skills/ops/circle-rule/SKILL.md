---
name: circle-rule
description: >-
  Apply when an Owner, Orch, or child enters a review and fix loop, or when
  a parent checks a child's loop. Use reviewer verdicts and fix pushes to
  track findings, decide when to stop a spoke, and hand off a fresh attempt.
---

```text
CIRCLE RULE (trial: 6 spokes, tune later) — applies to your own work and your children's.
ROUND = one reviewer verdict + one fix push, counted per open-findings set. A new spoke starts a new set.
CONVERGING = open findings shrink every round, no finding reopens, and fixes add fewer new findings than they close.
If the last verdict is only nits and the count is shrinking, finish. Don't abort a loop that is settling.
TRIP at the 3rd verdict with findings still open and not shrinking (or any finding reopened twice). Then:
 1. Stop. No more fix pushes on this spoke. Leave the branch as it is.
 2. Write the postmortem (5 lines): Attempts (what each round tried) / Shared assumption (what every failed fix took for granted) / Evidence (finding ids, commits, check output) / Axis for the next spoke / New direction.
 3. Pick the next spoke (A-F), each 60° from the last. Change one axis you haven't used. It must differ, not tweak:
    A premise · B approach/architecture · C scope · D tool or model · E order of work · F source of truth.
    Test: would every earlier postmortem's shared assumption still hold in the new spoke? If yes, pick again.
 4. Start the spoke with a fresh 3-round budget. Carry all postmortems forward. Don't carry the failed branch's code or reasoning.
 5. Post one status line: "Circle: spoke 3/6 (round 1/3) · tried: A premise, B approach · open findings 7→5".
ESCALATE only when all 6 spokes have failed, or sooner if a postmortem shows the goal itself is wrong.
 - Awake: ping with "NEEDS YOU: Circle exhausted on <task>", with the postmortems and the best spoke's result.
 - Asleep: don't idle. Leave the best spoke as a draft PR (no merge), park the rest, flag "NEEDS YOU: Circle exhausted", go on with other work.
PARENT WATCH (owners over children, orchs over their threads). Read each child's latest messages and recentRuns, not just status.
 - Look for the "Circle:" line, rising runCount with no shrinking findings, the same finding id returning, or a child still pushing fixes after round 3.
 - A child that trips tells its parent and does not retry upward. The parent decides.
 - Kill and relaunch fresh, don't nudge, when a child has burned 3 rounds with no shrink, reopens a finding, or ignores its trip. A queued nudge only adds rounds in a polluted context.
 - Relaunch with a clean brief: goal, the postmortems, the next unused axis. Never the transcript.
 - Track spokes in your own status: "child X: Circle spoke 3/6, tried A, B". The parent settles the dead child.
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

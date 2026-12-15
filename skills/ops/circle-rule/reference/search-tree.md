# Circle search for Owners and Orchs

The coordinator owns one budget of six spokes per task. Count each fix
attempt once, including Spoke 0, failed probes and replacements. A new
thread never resets the budget. Keep a ledger of axes, commits, verdicts
and remaining slots.

## Before each spoke

Pin the same base and verification command for all candidates. Recall prior
attempts by file and symptom, then inspect relevant problem IDs.

```sh
kioku brief --files src/cache.py,tests/ --query "timeout lock" --limit 5
kioku show "$problem_id"
```

Read tried axes, refuted assumptions, missed checks and verified fixes.
Add `--failed-only` to isolate dead ends. If the store is unavailable,
continue with the postmortems. An empty digest proves nothing.

Before edits, record a prediction and save the attempt ID for the judge.
Use a problem ID or a slug. Kioku reuses an open match in the same account
and repository or opens a problem for a new slug. To start without a slug,
replace `cache-timeout` with `--new "Cache writes time out under contention"`.

```sh
kioku predict cache-timeout --files src/cache.py,tests/test_cache.py \
  --axis B --assumption "Nested writes hold the lock" \
  --what "Move the write outside the lock" --predicted timeout,integrity
```

## Choose the starting path

For routine work, use Spoke 0 alone for at most three rounds. Count it
as slot 1 in status reports. Stop on success. Finish shrinking nits
without a beam. At the limit, send any remaining converging work to the
parent for review. Do not grant another push.

Trip before another push if verdict three shows no decrease in open
findings or a finding reopens twice. Preserve the branch. Summarise
attempts, shared assumption H0, evidence, next axis and new direction.

Hard flags allow an immediate beam. For example, recall may already
refute the proposed premise, or two reliable checks may contradict each
other. State H0 and cite the conflict before skipping Spoke 0.

## Run one orthogonal 3-wide beam

On a trip or hard flag, launch three parallel T3 threads in separate
worktrees from the pinned base. Give each the goal, checks, postmortems
and one distinct axis. Exclude the transcript and failed patch.

| Axis | Change |
| --- | --- |
| A | Premise about the cause |
| B | Approach or architecture |
| C | Scope of the fix |
| D | Tool or model |
| E | Order of work |
| F | Source of truth |

Require each probe to explain how its change breaks H0. Reject variants
that still require H0, even if they use different tools. Give each probe
at most two rounds. Children report to the coordinator and never launch
another beam. No recursive 3x3 fan-out.

Post one line per verdict. Use slot numbers for the range and identify
the current leader, or write `pending` until results arrive.

```text
Circle: spoke 1/6 (round 2/3) · tried: A premise · open findings 7→5
Circle: beam 2-4/6 (probe 1/2) · tried: B,C,F · best: F
```

Compare results on identical checks. Sort the following tuple
lexicographically, smallest first. Only a tie advances to the next field.

```text
(failing_checks_remaining ASC, open_non_nit_findings ASC, reopened_findings ASC, diff_lines ASC)
```

Count additions plus deletions against the base. A small diff cannot
offset a failing check. Require passing verification and resolution of
all substantive findings before accepting a winner.

## Narrow a passing patch

For a multi-hunk winner, set `base` and `candidate` to the pinned commit IDs.
Use the same trusted verification command as the probes. Choose a fresh output
path because `--out` overwrites any existing file.

```sh
circle-bisect --base "$base" --candidate "$candidate" \
  --cmd 'python3 -m pytest -q tests/test_cache.py' \
  --runs 2 --timeout 120 --out fix.patch
```

If `circle-bisect` is absent from PATH, use `python3 <hub>/tools/circle/bisect-hunks.py` with the same arguments.
Replace `<hub>` with the absolute path to the hub checkout.

The tool runs each check in a clean, detached worktree. In this example,
both base runs must fail and both candidate runs must pass. Each run has
a 120-second limit. If preflight fails, results disagree or a run times
out, stop and preserve the candidate.

Read the JSON report after delta debugging (ddmin). Compare `total_hunks`
with `kept_hunks` and `dropped_hunks`. The `cmd_runs` count excludes preflight.
For a deterministic check, `verified_minimal` means no single remaining hunk
can go without breaking the patch or the check. A smaller solution may exist.

Apply the patch at `patch_path` to a clean checkout of the base.
Repeat verification and review before replacing the candidate.

## Diagnose three failures

If all three probes fail verification, intersect the refuted assumptions
in their postmortems. Launch one read-only Diagnose pass. With a known
good and bad commit, use `git bisect` with the reproducer. Otherwise
split the remaining hypotheses into two groups and test a prediction
that distinguishes them. Repeat until evidence isolates the cause.

Diagnosis makes no fix attempt. Spend at most two remaining spokes on
targeted fixes, one at a time, within the six-spoke cap. Never launch a
second blind beam. If the budget runs out or the goal proves wrong,
send the best result and postmortems to the parent.

## Close every attempt

Before a probe settles, a judge distinct from the author checks its
commit and records the outcome against its prediction. Include evidence
for winners and failures. For a partial pass, the judge might run

```sh
kioku observe "$attempt_id" --judge "$judge" --evidence "$test_log" \
  --fixed timeout --missed integrity --passed 1 --total 2
```

Use actual check names and counts. Omit empty lists. If evidence or an
independent judge is missing, leave the attempt pending with the parent.

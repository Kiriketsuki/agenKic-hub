---
name: sim
description: >
  Use the shared KIMemory store (Self-Improvement Memory, SIM) for problems and facts.
  Use it before you edit a skill, hook, rule or agent instruction, after such an edit,
  and when a command, test or hook fails. Also use it to record or look up a user,
  project or reference fact. Triggers: "sim", "kimemory", "cite a problem", "open a
  problem", "predict", "observe an attempt", "pending attempts", "search memory",
  "remember this fact", "/sim".
origin: SIM, arXiv 2611.18856, App. D.1 to D.3 (adapted)
---

# sim: shared problem and fact memory

KIMemory is one store for Claude Code (across accounts), Codex, Antigravity, and T3 Code.
The data lives in your private KIMemory git repository. The `sim` CLI reads and
writes it. A SessionStart hook prints the index of open problems in scope, with the
marker `[KIMemory index]`.

## Record kinds

| Kind | Use it for |
|:---|:---|
| `fact` | A user, project or reference fact. Same role as the old auto-memory types |
| `problem` | A root-cause hypothesis, with an ordered list of attempts to fix it |

An attempt carries `what`, `files`, `predicted` and `author`. An observed outcome adds
`judge`, `evidence`, `fixed`, `missed`, `passed` and `total`. An attempt with no
outcome is **pending**. A migrated feedback memory is one problem with one
`backfilled` attempt. Backfilled attempts are never pending.

## Before an edit to a skill, hook, rule or agent instruction

1. Run `sim search "<words for the failure or goal>"`.
2. If a problem explains the cause, run `sim cite <id>`. Read `sim show <id>` first.
   Reuse its rationale. Check the domain and repo of each old attempt.
3. If no problem explains it, run `sim cite --new "<root cause, one sentence>"`.
4. Run `sim predict <problem-id> --what "<the edit and why>" --files a,b
   --predicted "<checks you expect to pass>"`. Keep the attempt ID it prints.

## After the edit

1. Leave the attempt pending. Do not judge your own edit.
2. Tell the user the attempt ID, so that a different agent or the user can judge it.

## To record an outcome (judge only)

```
sim observe <attempt-id> --judge <you> --evidence "<log, test run or link>" \
  --fixed t1 --missed t2 --passed 3 --total 4
```

The CLI refuses an outcome when the judge is the author or the evidence is empty.

## On a failure

Run `sim search "<error words>"` before you start a new diagnosis. Read the top hits
with `sim show <id>`.

## Facts

- Add: `sim fact add --type user|project|reference --name ... --description ... --body ...`
- List in scope: `sim fact list`
- Retire a wrong fact: `sim fact retire <id> --reason "..."`

## Other commands

| Command | Does |
|:---|:---|
| `sim read [--full]` | Print the index of open problems in scope |
| `sim pending` | List attempts with no outcome, oldest first |
| `sim merge FROM INTO` | Merge two problems. Both attempt histories stay |
| `sim merge --identical` | List open problems with the same name |
| `sim rebuild --check` | Rebuild the index. List broken lines and anomalies |

Scope: each record has `account` (a lowercase slug such as `personal` or `work`) and
`repo` (the git toplevel name, or `*` outside git). Place global flags (`--account`,
`--repo`, `--actor`, `--all-scopes`) before the subcommand, for example
`sim --all-scopes read`.

Optional `$KIMEMORY_DIR/config/accounts.json` maps `paths` and `config_dirs` to account
slugs. `skills-core.conf` links this skill into `~/.claude/skills/sim`. Other harnesses
need a symlink to `skills/core/sim`.

## Rules

- Never copy KIMemory data or private text into agenKic-hub. The hub is public.
- Commit and push `events*.jsonl` in KIMemory after a write session. The hook warns
  when the event log has uncommitted lines or the clone is behind origin.
- On a git conflict in `events*.jsonl`, keep both sides. The union driver does this.

---
name: kioku
description: >
  Use the shared kioku store (Self-Improvement Memory, SIM, formerly KIMemory) for
  problems and facts. Use it before you edit a skill, hook, rule or agent instruction,
  after such an edit, and when a command, test or hook fails. Also use it to record or
  look up a user, project or reference fact. Triggers: "kioku", "sim", "kimemory",
  "cite a problem", "open a problem", "predict", "observe an attempt", "pending
  attempts", "search memory", "remember this fact", "/kioku".
origin: SIM, arXiv 2611.18856, App. D.1 to D.3 (adapted)
---

# kioku: shared problem and fact memory

kioku is one store for Claude Code (across accounts), Codex, Antigravity, and T3 Code.
The data lives in your private kioku git repository. The `kioku` CLI reads and
writes it. A SessionStart hook prints the index of open problems in scope, with the
marker `[kioku index]`.

## Record kinds

| Kind | Use it for |
|:---|:---|
| `fact` | A user, project or reference fact. Same role as the old auto-memory types |
| `problem` | A root-cause hypothesis, with an ordered list of attempts to fix it |

An attempt carries `what`, `files`, `predicted` and `author`. It can also carry a
Circle `axis` and `assumption`. An observed outcome adds
`judge`, `evidence`, `fixed`, `missed`, `passed` and `total`. An attempt with no
outcome is **pending**. A migrated feedback memory is one problem with one
`backfilled` attempt. Backfilled attempts are never pending.

## Before an edit to a skill, hook, rule or agent instruction

1. Run `kioku search "<words for the failure or goal>"`.
2. If a problem explains the cause, run `kioku cite <id>`. Read `kioku show <id>` first.
   Reuse its rationale. Check the domain and repo of each old attempt.
3. If no problem explains it, run `kioku cite --new "<root cause, one sentence>"`.
4. Run `kioku predict <problem-id> --what "<the edit and why>" --files a,b
   --predicted "<checks you expect to pass>"`. Keep the attempt ID it prints.

## Before a Circle attempt

Run `kioku brief --files a.py,src/ --query "timeout lock" --limit 5` in scope.
Exact paths and directory prefixes match. Problems that also match the text rank first.
Read the axes, refuted assumptions and missed or fixed checks. Use `kioku show <id>`
for the full history.

Add `--failed-only` to keep attempts where the judge reported a miss or fewer
passes than the total. The digest lists their assumptions under `refuted`.
The default is five problems, with a cap of 25 lines. If the store is missing,
unreadable or busy, `brief` prints a diagnostic to stderr and exits 0.

Add `--axis B --assumption "Two writers compete for the lock"` to `kioku predict`
to record the premise. Both flags are optional. Use `A` through `F` or an empty axis.

## After the edit

1. Leave the attempt pending. Do not judge your own edit.
2. Tell the user the attempt ID, so that a different agent or the user can judge it.

## To record an outcome (judge only)

```
kioku observe <attempt-id> --judge <you> --evidence "<log, test run or link>" \
  --fixed t1 --missed t2 --passed 3 --total 4
```

The CLI refuses an outcome when the judge is the author or the evidence is empty.

## On a failure

Run `kioku search "<error words>"` before you start a new diagnosis. Read the top hits
with `kioku show <id>`.

## Facts

- Add: `kioku fact add --type user|project|reference --name ... --description ... --body ...`
- List in scope: `kioku fact list`
- Retire a wrong fact: `kioku fact retire <id> --reason "..."`
- Link facts or problems: `kioku fact link <from-id> <to-id> --type relates_to|supersedes|contradicts|belongs_to [--note "..."] [--weight 1.0]`
- Remove a link: `kioku fact unlink <from-id> <to-id> --type <edge-type> [--reason "..."]`

## Sirke (Circle Rule search loops)

- Open a loop: `kioku sirke open --title "..." --summary "..." [--slug ...] [--problem <id>] [--attempt <id>] --json`
- Record verdicts, spokes, comparisons, decisions, or escalations: `kioku sirke verdict|spoke|compare|decide|escalate <sirke-id> ... --json`
- Inspect loops: `kioku sirke show <id-or-slug> --json`, `kioku sirke list --json`
- Import legacy Circle JSONL logs idempotently: `kioku sirke import-circle <records-dir> --json`

## Other commands

| Command | Does |
|:---|:---|
| `kioku read [--full]` | Print the index of open problems in scope |
| `kioku pending` | List attempts with no outcome, oldest first |
| `kioku graph --json` | Export scoped facts, problems, attempts, fact links, and Sirke loops |
| `kioku merge FROM INTO` | Merge two problems. Both attempt histories stay |
| `kioku merge --identical` | List open problems with the same name |
| `kioku rebuild --check` | Rebuild the index. List broken lines and anomalies |

Scope: each record has `account` (a lowercase slug such as `personal` or `work`) and
`repo` (the git toplevel name, or `*` outside git). Place global flags (`--account`,
`--repo`, `--actor`, `--all-scopes`) before the subcommand, for example
`kioku --all-scopes read`.

Optional `$KIOKU_DIR/config/accounts.json` (legacy `$KIMEMORY_DIR` also works as a
fallback) maps `paths` and `config_dirs` to account slugs. `skills-core.conf` links
this skill into `~/.claude/skills/kioku`. Other harnesses need a symlink to
`skills/core/kioku`.

## Rules

- Never copy kioku data or private text into agenKic-hub. The hub is public.
- Commit and push `events*.jsonl` in kioku after a write session. The hook warns
  when the event log has uncommitted lines or the clone is behind origin.
- On a git conflict in `events*.jsonl`, keep both sides. The union driver does this.

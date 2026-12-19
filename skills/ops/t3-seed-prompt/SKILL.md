---
name: t3-seed-prompt
description: >-
  Build the seed prompt (the first brief) for a new T3 thread from its role:
  long-lived or one-shot Owner, Orch, Build, Fix, Test, Review, Diagnose,
  Plan, Auditor, or Test bed. Fills title, project, machine, parent, task and
  done slots, and adds the universal rules and the Circle rule. Adds a team
  add-on only when --addon is passed. Use before t3_thread_launch, or when
  the user or chief-of-staff bot asks for a seed prompt, brief or opening for
  a thread (/t3-seed-prompt).
---

# T3 seed prompt

This skill builds the first message of a new T3 thread. One command gives the full brief for the role, so nobody rewrites the rules for each thread.

## What a seed prompt holds

Each seed prompt has five parts, in this order.

1. The frame: title, project, machine, parent, task and done criteria. See [frame.md](assets/frame.md).
2. The role block. See [assets/roles/](assets/roles/).
3. The universal core: naming, ownership, children, lifecycle, reporting, asleep rule, bot hook and scope. See [core.md](assets/core.md).
4. The Circle rule, copied from the [circle-rule skill](../circle-rule/SKILL.md).
5. An optional team add-on, only with `--addon <path>`. See [team-add-on.example.md](assets/team-add-on.example.md).

## Roles

| Role key | Title prefix | Use it for |
|:---|:---|:---|
| `owner-long` | `Owner:` | Owns a project or area end to end. Snoozes with no end date when idle. |
| `owner-oneshot` | `Owner:` | Owns one job. Settled when done. |
| `orch` | `Orch:` | Coordinates several children or owners for one push (`Orch: <area> · <slug> #123`). |
| `build` | `Build:` | Writes code. |
| `fix` | `Fix:` | Fixes a bug. |
| `test` | `Test:` | Writes or runs tests. |
| `review` | `Review:` | Reviews a PR or an area. |
| `diagnose` | `Diagnose:` | Finds a root cause. Read-only. |
| `plan` | `Plan:` | Plans work. No code. |
| `audit` | `Review:` | Audits alone first, then compares notes with an earlier thread (`--compare`). |
| `testbed` | `Scratch:` | Runs an experiment. Nothing merges. |

The script checks that the title starts with the role's prefix.

## Use it with the script

Run the script with Node.js 18 or later. Use the copy beside the installed skill.

```sh
node "<skill directory>/seed.mjs" --role build \
  --title "Build: sync · conflict-resolver #41" \
  --project "notes-app" --machine "workstation" \
  --parent "Orch: notes-app · sync-rewrite #40" \
  --slug "sync-rewrite" \
  --task "Add the three-way conflict resolver on branch feature/41-sync-rewrite." \
  --done "The PR is open with green CI and the resolver tests pass."
```

- Add `--slug <kebab-slug>` to carry a two to three word canonical slug into child briefs.
- Run [reframepen](../../core/reframepen/SKILL.md) first when turning a raw GitHub issue or worker redirect into `--task` and `--done`.
- Add `--addon <path>` only for a thread belonging to a team group with an add-on file. If group membership is unknown, leave it out.
- Add `--compare "<thread title>"` for the `audit` role.
- Run `node seed.mjs --list` to see the role keys.
- Paste the output as the opening message of `t3_thread_launch`. Leave `delegatedFrom` unset.

The script fails on an unknown role, an empty slot, a wrong title prefix, or a missing asset file. It also rejects an `Orch:` title with no short kebab slug.

## Use it by hand

If a session cannot run Node.js, build the prompt from the files.

1. Copy the text block from [frame.md](assets/frame.md).
2. Replace each `{{slot}}` with its value.
3. Replace `{{role}}` with the text block of the role file.
4. Replace `{{core}}` with the text block of [core.md](assets/core.md).
5. Replace `{{circle}}` with the text block of the circle-rule skill.
6. For a confirmed team-group thread, replace `{{addon}}` with the add-on text block. Otherwise delete `{{addon}}`.

## Worked examples

The [examples](examples/) folder holds one generated prompt per role, plus `team-orch.txt` with the example add-on. Read one to see the full output before you launch a thread.

After you change a template, run `examples/make.sh` and commit the result. Then run `tests/seed.test.sh`. The test fails on a stale example. It also fails when a prompt without `--addon` includes team add-on text.

## Rules for the templates

- Keep all project-group text in its own add-on file. The core, the frame and the role files name no project group.
- Keep one source for each rule. The core points to the t3-thread-naming skill for the full rules, and the circle-rule skill stays the only copy of the Circle rule.
- Use `{{slot}}` only for fields that the script fills. Write `<placeholder>` for text that the receiving thread fills.

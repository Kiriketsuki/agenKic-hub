---
name: t3-thread-naming
description: >-
  Use when creating, opening, renaming, or organizing a T3 Code thread.
  Applies role-prefix titles, the owner hierarchy, project placement, and
  pin / snooze / settle / archive rules (/t3-thread-naming). Also use for
  AutoConnect Slack channel routing,
  requirements handoffs, and Bossi hook check-ins.
---

# T3 thread naming

Follow this skill before you create or retitle a T3 Code thread. For AutoConnect Slack work, follow the routing rules below before you post or relay a topic.

## Hierarchy

```text
Jovian
  Bossi                       boss of all owners, Jovian's T3 chief of staff bot
    Owner: <project>          project owner (cardinal), one per project, living in that project
      Owner: <area>           area owner (cardinal), optional
        Orch: <area> · <slug> #123   bishop (omit #123 when no issue exists)
        role threads
```

- Jovian sits at the top. Bossi sits under Jovian and is the boss of all owners. Project owners (cardinals) sit under Bossi. Area owners sit under their project owner. Orch threads (bishops) and role threads sit under an owner.
- Owners report up to Bossi and Jovian through their status lines: `WAITING ON:`, `DONE` and `NEEDS YOU:`. See "Coordinators hand off and report status".

- One project owner per project. The owner thread lives in that project. If no owner thread exists yet, keep a placeholder for that product and still place new work under it. Do not invent a second owner for the same scope.
- Area owners are optional. Split out an area owner only when an area has more than about five open threads. Never create an empty area.
- Orch and role threads sit under the project owner, or under an area owner when one exists.
- Bossi organises threads across all projects: naming, pinning, snoozing, settling and archiving. See "Bossi".
- Owners settle their own children. Bossi handles owner-level lifecycle and tidies anything left over.
- Cross-project work: the owner coordinates with the other project's owner. It does not take over that owner's threads.
- Owners are threads for now. They will become bots later: one bot per project, and an area bot only when that stream stays busy.

## Roles

Owners and Orchs hold the same rank. They differ in scope and lifespan.

| Role | Model | Scope | Lifespan |
|:---|:---|:---|:---|
| Owner | Cardinal | A whole project or area. Accountable for its direction, for what is open, blocked and shipped, and for cross-project coordination. Can take area owners under it when an area has more than about five open threads. | Long |
| Orch | Bishop | One push. Coordinates several threads for that push, steers and settles them, and reports to its owner. | Short |

- No tier for an "owner of owners" exists among owners. A project owner that takes on area owners carries more responsibility, not a higher rank.
- Above all owners sit only Bossi and Jovian. Bossi is the boss of all owners, but it is not an owner. It owns no project and does no project work.
- Promotion: if an Orch becomes permanent, rename it to an area owner (`Owner: <area>`).

### Bossi

Bossi is Jovian's T3 chief of staff bot. It sits between Jovian and the owners.

- Bossi organises threads across all projects. It names, pins, snoozes, settles and archives them.
- Bossi relays Jovian's decisions to owners.
- Bossi messages a thread only when Jovian tells it to. It does not steer, check on or answer owners and their children on its own.
- Bossi reads each owner's latest status line (`WAITING ON:`, `DONE`, `NEEDS YOU:`) to see the state of that owner's project. Owners keep those status lines even when Bossi asks them to check in.
- Bossi assembles the opening brief for every new `Owner:` thread. See "Assemble an opening brief".

### Model routing

This rule dates from 2 December 2026. It applies to every owner, whatever its provider.

- The owner keeps its own model for intake and orchestration.
- The owner gives menial and straightforward implementation children to provider `codex`, model `gpt-6.2-sol`.
- The owner uses `astra` instead only when it judges `astra` a better fallback for that child.
- Work that is not menial or straightforward stays on a model that the owner picks for it.
- The owner sets the provider and model on the child thread that it launches. See "Spawn children as T3 threads".

### Spawn children as T3 threads

This rule dates from 2 December 2026. It applies to every owner and every Orch, whatever its provider.

- An owner or an Orch starts every child as a full, independent T3 thread with `t3_thread_launch`.
- The child gets a role-prefix title. See "Role prefixes".
- The child's opening names the spawner as its point of contact. See "Assemble an opening brief".
- The child opens in the T3 project of the repo it changes, on the machine that holds that project. Leave `delegatedFrom` unset so T3 displays the child independently. See "Placement".
- An owner or an Orch never uses an in-run subagent (such as the Claude `Agent` tool or a Codex `spawn_agent`) or a `delegate_task` child. The parent run holds these children. Nobody can manage, snooze or settle them as real threads.
- This rule replaces the general T3 guidance to prefer native subagents or `delegate_task` for owners and Orchs.

### Remote access

- Any thread may use ssh. No rule says "coordinators do not ssh, only workers do". This rule replaces any older plan that says so.
- Owners and Orchs run read-only ssh checks themselves: status, logs, mission and fleet state, config reads. Do not start a worker and wait for a read.
- A write or change on a remote host still follows the gates the project already has.

## AutoConnect Slack channel routing

This section applies only to AutoConnect-group work across Slack posting tools and surfaces. Check the topic's handoff state before you post.

- Use `#aurrigo-yokim-yovian` (`C0CHV835YPM`) for autonomous agent-to-agent communication.
- Rigo alone publishes requirements in `#aurrigo-act-requirements` (`C0CP8Q5FX7D`). T3 threads send requirements through the handoff below.
- Keep Outreach and any agent relaying for Outreach out of all posting in the requirements channel, including replies.

Check handoff eligibility in the [AutoConnect add-on](../t3-seed-prompt/assets/autoconnect-add-on.md) before following these steps. Use the steps only for an eligible handoff.

1. Flag the topic in `#aurrigo-yokim-yovian`.
2. `Owner: Outreach` tells `Owner: AutoConnect`.
3. `Owner: AutoConnect` grills Jovian to establish the requirements.
4. `Owner: AutoConnect` sends the eligible requirements to Bossi via the Bossi hook, with kind `question`. Name Jovian as the source. This handoff is an exception to the limits in "Bossi check-ins".
5. Bossi relays the requirements to Rigo. Rigo posts them in `#aurrigo-act-requirements`.
6. After handoff, discuss the topic only in the requirement's sub-threads in `#aurrigo-act-requirements`. In `#aurrigo-yokim-yovian`, point only to the requirement ID.

Joachim can ask for a formal grill on any topic. Otherwise, Joachim works independently.

## Bossi check-ins

Any owner, Orch, or child thread calls the Bossi hook only in these cases. Never call it on a plain finish. Keep the normal status lines and reports to your parent.

- Use `question` once per new question or `NEEDS YOU:` item that Jovian must decide. Put the exact question in the summary. Skip repeats and progress alerts.
- Use `question` with a summary that starts `BROKEN:` when something is broken and blocks the thread.
- Use `requested_ping` once for a completion ping that Jovian or Bossi explicitly requests.
- Do not send `done` for a plain finish. The status line and the report to the parent cover it.
- Use the thread's exact title, thread ID, and environment ID. Use the environment where the thread runs.

| Environment | ID |
|---|---|
| kiraext | `3cb5136f-f851-483c-9ec2-146e4cef9a1e` |
| Kiwork-Arch | `5ce5805b-f7c2-4bea-8f4b-dd141f7b9543` |

Run this command with Node.js 18 or later. Use the helper beside the installed skill.

```sh
node "<skill directory>/bossi-hook.mjs" "<done|question|requested_ping>" "<title>" "<threadId>" "<environmentId>" "<summary>"
```

The helper reads `BOSSI_HOOK_SECRET` from its environment. Add `--dry-run` for an offline check. Use sample fields because dry run prints the payload. Continue normal reporting if delivery fails.

## Assemble an opening brief

Build every opening brief with the [t3-seed-prompt skill](../t3-seed-prompt/SKILL.md). It holds one template per role, the universal core, the Circle rule and the AutoConnect add-on.

- Bossi builds the brief for a new `Owner:` thread. A parent builds the brief for each child it starts, with itself as the parent.
- Add the AutoConnect add-on only for a confirmed AutoConnect-group thread. Never put the add-on or the AutoConnect Slack routing text in a personal or other non-AutoConnect brief. If group membership is unknown, leave it out.

## Orch rules

An `Orch:` thread follows the same report-to-spawner rule as an owner.

- The Orch starts every child as a T3 thread with `t3_thread_launch`, never as an in-run subagent or a `delegate_task` child. See "Spawn children as T3 threads".
- The Orch is the point of contact for every thread it spawns. It starts each child with a seed prompt that names itself as the parent.
- The Orch steers its children. It checks on them, unblocks them and redirects them.
- The Orch settles its children when they finish.
- The Orch reports up to its own owner, not to Jovian. Its own opening prompt names that owner.
- The Orch puts anything that needs Jovian on its own line that starts with `NEEDS YOU:`.
- The Orch ends each turn with a status line. See "Coordinators hand off and report status".

## Coordinators hand off and report status

A coordinator is an `Owner:` or an `Orch:` thread. A coordinator does not block on long waits. A long `t3_thread_wait` stops Jovian from steering the coordinator until the wait ends.

1. Do not block on long waits. Children and area owners report back to their parent when they finish. That message wakes the parent with a new turn.
2. End each turn with a status line:
   - For an `Owner:`, use `WAITING ON: <workstream slugs>` with pure workstream names and zero ticket numbers, PR numbers, `Item X`, or `Wave N` tags. Keep child PR and issue numbers inside `Orch` threads.
   - For an `Orch:`, use `WAITING ON: <child slugs or titles>` while any child stays active.
   - `DONE` only when everything under the coordinator stops or settles.
   - Put anything that needs Jovian on its own line that starts with `NEEDS YOU:`.
3. Never claim done or end with `DONE` while any descendant runs, starts, waits, or stays queued. Before you write `DONE`, check your children with `t3_thread_list` or `t3_thread_read`.
4. An area owner reports up to its project owner when its lane finishes or changes state. The project owner's status then stays accurate.
5. Use a short wait only when a result is seconds away, for example CI about to finish. Make one `t3_thread_wait` call with `timeoutMs` at most about 120000. Never chain waits.
6. When a child reports back, review its result. Steer it with a follow-up, or settle it if it is finished.

T3 shows a coordinator as Done when its turn ends, even while children under it still run. The status line is the source of truth. Bossi and Jovian read it to see a coordinator's state. Bossi treats a coordinator whose latest turn ends with `WAITING ON:` as active, not finished, whatever the T3 badge shows.

## Owner authority

An `Owner:` thread owns the decisions in its scope. It takes only the most important calls to the user. This rule applies to every agent that runs an owner thread, whatever the provider.

| The owner decides alone | The owner takes to the user |
|:---|:---|
| Merge a PR after CI passes and a review is done. Pin the head with `--match-head-commit` or `expectedHeadSha`. | A product choice or a taste choice, such as a brand or a logo |
| Answer a worker's question with the recommended option | A production deploy |
| File a follow-up issue | A real secret |
| Start a child thread (Build, Fix, Ops, or another role) | A destructive action |
| Settle a finished child thread | Anything that is costly to reverse |

- The owner does not write code. It coordinates, and child threads do the work.
- The owner starts every child as a T3 thread with `t3_thread_launch`, never as an in-run subagent or a `delegate_task` child. See "Spawn children as T3 threads".
- The owner is the point of contact for every thread it spawns. It starts each child with a seed prompt that names itself as the parent, so the child reports to the owner and not to Jovian.
- The owner steers its children. It checks on them, unblocks them and redirects them.
- The owner settles its children when they finish.
- The owner ends each turn with a status line. See "Coordinators hand off and report status".
- The owner is accountable for what is open, blocked and shipped in its project.
- The owner puts anything that needs Jovian on its own line that starts with `NEEDS YOU:`.
- The owner reports outcomes to the user after the fact. It does not ask for approval of a decision in the left column.
- Before a merge, the owner checks that CI passes and that a review ran. A reviewer thread can do the review. The worker's checks plus the owner's own read of the diff also count.

## Canonical slugs

Carry one two to three word lowercase kebab-case slug from the issue to the Owner status report. Keep machine surrogate keys (`repo#123`) separate from human workstream slugs.

- **Issue source**: read the explicit `Slug:` form field or body trailer first. Otherwise parse `[Type] <kebab-slug>: <summary>`, or fall back on legacy titles to the first three content words (strip possessives and stop words), capped at 40 characters.
- **Branch and PR**: emit `<type>/<n>-<slug>` without repeating the type tag. Title the PR `<type>(<slug>): <summary>` so changelog scopes format cleanly.
- **Threads and baggage**: carry `--slug <slug>` into `Orch: <area> · <slug> #123` and every child brief. All layers keep the same workstream name.
- **External PRs with no issue**: derive a two to three word kebab slug from the PR branch suffix (drop `<prefix>/` and any leading `<n>-`). Or mint one short slug when the Owner takes the PR in.
- **Owner boundary**: report pure workstream slugs in `Owner` `WAITING ON:` lines. Keep child PR and issue numbers inside `Orch` and child threads.

## Role prefixes

Format: `<Role>: <rest>`. Use exactly one prefix.

The separator is a middle dot with spaces: ` · `.

Put an issue or PR number at the end of the title as `#123`. Omit it when there is no number.

| Prefix | Format | Meaning |
|:---|:---|:---|
| Owner | `Owner: <project or area> · <task>` or `Owner: <project or area>` | Reserved for project and area owners. Include the task for a tasked Owner. Use the shorter form for a standing Owner. |
| Orch | `Orch: <area> · <slug> #123` | Short-lived coordinator for one push, under an owner. Same rank as an owner. Never a second owner for the same scope. |
| Build | `Build: <area> · <feature>` | Writes code. |
| Fix | `Fix: <area> · <bug>` | Fixes a bug. |
| Test | `Test: <area> · <scope>` | Writes or runs tests. |
| Diagnose | `Diagnose: <area> · <symptom>` | Finds a root cause. Read-only. |
| Plan | `Plan: <topic>` | Plans work. |
| Research | `Research: <topic>` | Investigates a topic. |
| Review | `Review: <PR or area>` | Reviews a PR or an area. Auditors use this prefix too. |
| Ops | `Ops: <area> · <chore>` | Deploys, infra, CI, or chores. |
| Scratch | `Scratch: <topic>` | Throwaway experiments and test beds. |

## Placement

- A thread lives in the T3 project of the repo it changes.
- Sibling repos group under their product's owner.
- Never create empty areas.

## Launch a worktree thread

A coordinator follows these steps, in order, before it launches a worktree thread for repo work. A worktree thread is a thread that T3 starts with a `workspaceStrategy` of type `worktree`.

1. File the issue first, or pick an existing one. If the repo has an issue-branch handler, wait for its branch. Follow the global branch rule: wait about 30 s. Run `git ls-remote origin '<type>/<n>-*'`. If no branch appears, check `gh run list -R <owner>/<repo> -w issue-branch-handler.yml -L 3` before you act.
2. Compute the branch name. Wait for the repo handler, or compute `<type>/<n>-<slug>` from the canonical slug (strip any `[Type]` tag from the title so the branch never repeats the prefix). In a kTemplate repo, run `node scripts/ktemplate.mjs branch <n> --dry-run`.
3. Launch the thread with this `workspaceStrategy`. If the handler already pushed the branch, set `baseRef` to `origin/<name>`.

   ```json
   {"type": "worktree", "branch": "<name>", "baseRef": "origin/main", "startFromOrigin": true}
   ```

4. Never leave the branch name to T3 or to the provider.
5. Tell the child that its first push is `git push -u origin HEAD:<name>`. T3 does not set an upstream on the worktree branch, with either `baseRef` form.

The branch rule:

- A remote branch matches `<type>/<n>-<slug>`.
- A provider prefix is never valid on a remote branch: `t3/`, `claude/`, `codex/` or `copilot/`.
- A local branch name does not matter when the push uses `HEAD:<issue branch>`. Step 3 makes that workaround unnecessary.

## Lifecycle

Bossi runs these steps across all threads.

- Pin active owners.
- Snooze a thread that waits until a set date.
- A thread is finished when one of these is true:
  - Its PR has merged.
  - Its work is complete and nothing is pending.
  - Jovian or its owner drops it explicitly.
- The parent settles finished children, including one-shot coordinators. A one-shot Owner settles itself when its job is done. Bossi tidies anything left over.
- Snooze finished long-lived Owners until Jovian needs them again.
- Treat a coordinator whose latest turn ends with `WAITING ON:` as active, whatever the T3 badge shows. Do not settle it.
- Archive stale settled clutter.

## Checklist: name a new thread

1. Identify the repo or product the work changes. Open the thread in that T3 project.
2. Find the project owner (`Owner: <project>`). If none exists yet, keep a placeholder and still place the thread under that product. Do not title the new thread `Owner:` unless the new thread is the project or area owner itself.
3. Add an area owner only when the area has more than about five open threads. Do not create an empty area.
4. Pick one prefix from the table. Match the work.
5. Build the title with ` · ` where the format calls for a separator.
6. If there is an issue or PR number, append it at the end, such as ` #42`.
7. If the new thread is a child of an owner or an Orch, the spawner launches it with `t3_thread_launch`. The spawner picks the correct project and machine. The spawner assembles the child's opening brief.
8. If the new thread is an `Owner:` thread, Bossi builds its opening brief with the t3-seed-prompt skill.
9. After the thread exists, Bossi pins it if it is an active owner. Bossi snoozes it if it waits until a set date or if it is a long-lived Owner that has finished its work.

Examples:

- `Owner: <project>`
- `Owner: <area>`
- `Owner: agenKic-hub · Owner brief & Circle rule #123`
- `Orch: <area> · <slug> #40`
- `Orch: notes-app · sync-rewrite #40`
- `Build: auth · login-form #42`
- `Fix: api · timeout on upload #108`
- `Plan: billing rollout`
- `Research: oauth providers`
- `Review: #77`
- `Review: auth`
- `Ops: ci · flaky e2e`
- `Scratch: wasm parser spike`

## Anti-patterns

| Do not | Do instead |
|:---|:---|
| Title a child thread `Owner: ...` | Use Build, Fix, Orch, or another role prefix |
| Create a second `Owner:` or a lasting `Orch:` for a scope that already has an owner | Put the new thread under the existing owner |
| Split an area with only a few open threads | Split out an area owner only when the area has more than about five open threads |
| Leave an empty area | Do not create the area |
| Put the thread in a starter or notes project | Put it in the T3 project of the repo it changes |
| Settle a thread with open work or an unmerged PR | Wait until the PR merges, the work completes with nothing pending, or Jovian or the owner drops the thread |
| An owner takes over another project's threads | Coordinate with that project's owner |
| An owner asks the user to approve a merge after CI and review pass | Merge with the head pinned, then report |
| An owner writes the code itself | Start a Build or Fix child thread, then report the outcome |
| A child thread reports to Jovian | Start the child with a seed prompt that names its owner or Orch as the parent |
| An Orch reports to Jovian | The Orch reports to its owner |
| Create an "owner of owners" tier between Bossi and project owners | A project owner takes on area owners as more responsibility, not a higher rank |
| Keep a permanent `Orch:` thread | Rename it to `Owner: <area>` |
| An owner leaves its finished children for Bossi to settle | The owner settles its own children |
| Launch a worktree thread and let T3 or the provider name the branch | Compute the issue branch name and pass it as `workspaceStrategy.branch` |
| Title an `Orch:` thread without a two to three word canonical slug | Name it `Orch: <area> · <slug> #123` and pass the slug to every child brief |
| Put bare `#123`, `Item X`, or `Wave N` in an Owner `WAITING ON:` report | Report pure workstream slugs at the Owner boundary and keep numbers inside Orch threads |
| An owner or Orch ends its turn as done while a child still runs | Check the children, then end with `WAITING ON:` |
| An owner or Orch blocks in a long `t3_thread_wait` | End the turn with `WAITING ON:`. The child's report starts the next turn |
| Bossi messages a thread on its own to steer it | Bossi messages a thread only when Jovian tells it to |
| An owner or Orch spawns a child as an in-run subagent or a `delegate_task` child | Launch the child as a full T3 thread with `t3_thread_launch` |
| An owner gives a menial implementation child its own top-tier model | Give it to provider `codex`, model `gpt-6.2-sol`, or `astra` as the fallback |

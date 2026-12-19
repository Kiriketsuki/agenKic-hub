---
name: t3-thread-naming
description: >-
  Use when creating, opening, renaming, or organizing a T3 Code thread.
  Applies role-prefix titles, the owner hierarchy, project placement, and
  pin / snooze / settle / archive rules (/t3-thread-naming). Also use for
  optional team Slack channel routing,
  requirements handoffs, and bot hook check-ins.
---

# T3 thread naming

Follow this skill before you create or retitle a T3 Code thread. For teams that route work over Slack, follow the optional routing rules below before you post or relay a topic.

## Hierarchy

```text
The user
  Chief-of-staff bot          boss of all owners, T3 chief-of-staff bot
    Owner: <project>          project owner (cardinal), one per project, living in that project
      Owner: <area>           area owner (cardinal), optional
        Orch: <area> · <slug> #123   bishop (omit #123 when no issue exists)
        role threads
```

- The user sits at the top. The chief-of-staff bot sits under the user and acts as the boss of all owners. Project owners (cardinals) sit under the chief-of-staff bot. Area owners sit under their project owner. Orch threads (bishops) and role threads sit under an owner.
- Owners report changes, waits and new decisions to the chief-of-staff bot and the user. See "Coordinators hand off and report status".

- One project owner per project. The owner thread lives in that project. If no owner thread exists yet, keep a placeholder for that product and still place new work under it. Do not invent a second owner for the same scope.
- Area owners are optional. Split out an area owner only when an area has more than about five open threads. Never create an empty area.
- Orch and role threads sit under the project owner, or under an area owner when one exists.
- The chief-of-staff bot organises threads across all projects: naming, pinning, snoozing, settling and archiving. See "Chief-of-staff bot".
- A child settles itself in the turn it hands back. The chief-of-staff bot handles owner-level lifecycle and tidies anything left over.
- Cross-project work: the owner coordinates with the other project's owner. It does not take over that owner's threads.
- Owners are threads for now. They will become bots later: one bot per project, and an area bot only when that stream stays busy.

## Roles

Owners and Orchs hold the same rank. They differ in scope and lifespan.

| Role | Model | Scope | Lifespan |
|:---|:---|:---|:---|
| Owner | Cardinal | A whole project or area. Accountable for its direction, for what is open, blocked and shipped, and for cross-project coordination. Can take area owners under it when an area has more than about five open threads. | Long |
| Orch | Bishop | One push. Coordinates and steers several threads for that push and reports to its owner. | Short |

- No tier for an "owner of owners" exists among owners. A project owner that takes on area owners carries more responsibility, not a higher rank.
- Above all owners sit only the chief-of-staff bot and the user. The chief-of-staff bot is the boss of all owners, not an owner itself. It owns no project and does no project work.
- Promotion: if an Orch becomes permanent, rename it to an area owner (`Owner: <area>`).

### Chief-of-staff bot

The chief-of-staff bot sits between the user and the owners.

- The chief-of-staff bot organises threads across all projects. It names, pins, snoozes, settles and archives them.
- The chief-of-staff bot relays the user's decisions to owners.
- The chief-of-staff bot messages a thread only when the user tells it to. It does not steer, check on or answer owners and their children on its own.
- The chief-of-staff bot reads each owner's latest report (`CHANGED:`, `WAITING ON:` or `DONE`, and `NEEDS YOU:`). Owners keep that format even when the bot asks them to check in.
- The chief-of-staff bot assembles the opening brief for every new `Owner:` thread. See "Assemble an opening brief".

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

## Team Slack channel routing

This section is optional and applies only when a team routes work across Slack channels. Check the topic's handoff state before you post.

- Use `#team-agents` (`<agents-channel-id>`) for agent-to-agent working traffic.
- Let a dedicated requirements coordinator publish formal requirements in `#team-requirements` (`<requirements-channel-id>`). T3 threads send requirements through the handoff below.
- Keep external-comms owners and relay agents out of all posting in `#team-requirements`, including replies.

Check handoff eligibility in the [team add-on example](../t3-seed-prompt/assets/team-add-on.example.md) before following these steps. Use the steps only for an eligible handoff.

1. Flag the topic in `#team-agents`.
2. The originating owner notifies `Owner: <product>`.
3. `Owner: <product>` interviews the user to establish the requirements.
4. `Owner: <product>` sends eligible requirements to the chief-of-staff bot via the bot hook, with kind `question`. Name the user as the source. This handoff is an exception to the limits in "Bot check-ins".
5. The chief-of-staff bot relays the requirements to the requirements coordinator. The requirements coordinator posts them in `#team-requirements`.
6. After handoff, discuss the topic only in the requirement thread inside `#team-requirements`. In `#team-agents`, point only to the requirement ID.

Any team lead can request a formal interview on a topic when shared alignment is required.

## Bot check-ins

Any owner, Orch, or child thread calls the bot hook only in these cases. Never call it on a plain finish. Keep the normal status lines and reports to your parent.

- Use `question` once per new question or `NEEDS YOU:` item that the user must decide. Put the exact question in the summary. Skip repeats and progress alerts.
- Use `question` with a summary that starts `BROKEN:` when something breaks and blocks the thread.
- Use `requested_ping` once for a completion ping that the user or chief-of-staff bot explicitly requests.
- Do not send `done` for a plain finish. The status line and the report to the parent cover it.
- Use the thread's exact title, thread ID, and environment ID. Use the environment where the thread runs.

| Environment | ID |
|---|---|
| `<workstation>` | `<env-uuid-workstation>` |
| `<dev-server>` | `<env-uuid-dev-server>` |

Run this command with Node.js 18 or later. Use the helper beside the installed skill.

```sh
node "<skill directory>/bossi-hook.mjs" "<done|question|requested_ping>" "<title>" "<threadId>" "<environmentId>" "<summary>"
```

The helper reads `BOT_HOOK_URL` and `BOT_HOOK_SECRET` from its environment. Add `--dry-run` for an offline check. Use sample fields because dry run prints the payload. Continue normal reporting if delivery fails.

## Assemble an opening brief

Build every opening brief with the [t3-seed-prompt skill](../t3-seed-prompt/SKILL.md). It holds one template per role, the universal core, the Circle rule, and optional `--addon <path>` support.

- The chief-of-staff bot builds the brief for a new `Owner:` thread. A parent builds the brief for each child it starts, with itself as the parent.
- Before launching or steering non-trivial child threads from raw issues, run [reframepen](../../core/reframepen/SKILL.md) so the coordinator commits to one direction and sharpens `--task` and `--done`.
- Pass `--addon <path>` only for a thread that belongs to a team group with an add-on file. Never put a group add-on or team Slack routing text in an unrelated brief. If group membership is unknown, leave it out.

## Orch rules

An `Orch:` thread follows the same report-to-spawner rule as an owner.

- The Orch starts every child as a T3 thread with `t3_thread_launch`, never as an in-run subagent or a `delegate_task` child. See "Spawn children as T3 threads".
- The Orch is the point of contact for every thread it spawns. It starts each child with a seed prompt that names itself as the parent.
- The Orch steers its children. It checks on them, unblocks them and redirects them.
- The Orch tracks open PRs that its children hand back. Each child settles itself.
- The Orch reports up to its own owner, not to the user. Its own opening prompt names that owner.
- The Orch ends each turn with the report below.

## Coordinators hand off and report status

A coordinator is an `Owner:` or an `Orch:` thread. A coordinator does not block on long waits. A long `t3_thread_wait` stops the user from steering the coordinator until the wait ends.

End each turn with this short report. Keep the full lists on one [tracker page](../orchestration-tracker/SKILL.md).

```text
CHANGED: <only what moved since the last turn, one line per change>
WAITING ON: chase <slugs I act on> · watch <slugs someone else owns> · full list <tracker link>
NEEDS YOU: <new decisions only, in full> (<n> open on the tracker) | nothing
```

- Keep the `WAITING ON:` prefix. The chief-of-staff bot reads it to identify active coordinators.
- Owners list only workstream slugs under `chase` and `watch`. Orchs use child slugs. Keep ticket and PR numbers inside Orch and child threads.
- Leave earlier requests on the tracker. If the user has no new decision to make, write `NEEDS YOU: nothing`.
- Replace the waiting line with `DONE` only when nothing remains open in your lane. Check the tracker. Check your children with `t3_thread_list` or `t3_thread_read`. Never claim `DONE` while any descendant runs, starts, waits, or stays queued.
- Children and area owners report back to their parent when they finish. That message wakes the parent with a new turn.
- An area owner also reports to its project owner when its lane changes state.
- Use a short wait only when a result is seconds away, for example CI about to finish. Make one `t3_thread_wait` call with `timeoutMs` at most about 120000. Never chain waits.
- When a child reports back, review its result. Track any open PR it hands back until the PR closes.

T3 can show Done while children still run. The bot and the user rely on the report even when the badge says Done.

## Owner authority

An `Owner:` thread owns the decisions in its scope. It takes only the most important calls to the user. This rule applies to every agent that runs an owner thread, whatever the provider.

| The owner decides alone | The owner takes to the user |
|:---|:---|
| Merge within the limits in "Merge levels" below. Pin the head with `--match-head-commit` or `expectedHeadSha`. | A product choice or a taste choice, such as a brand or a logo |
| Answer a worker's question with the recommended option | Any High change, including a production deploy |
| File a follow-up issue | A real secret |
| Start a child thread (Build, Fix, Ops, or another role) | A destructive action |
| Take responsibility for an open PR that a child hands back | Anything that is costly to reverse |

- A lane that may write and merge (Owner, Orch, Build or Fix) makes a Small change it finds, merges it and reports after.
- A read-only or no-merge lane (Review, Diagnose, Plan, Audit, Test or Scratch) reports the Small change to its parent and does not make it.
- Never start a separate build thread for a Small change.
- For other changes, the owner coordinates and child threads do the work.
- The owner starts every child as a T3 thread with `t3_thread_launch`, never as an in-run subagent or a `delegate_task` child. See "Spawn children as T3 threads".
- The owner is the point of contact for every thread it spawns. It starts each child with a seed prompt that names itself as the parent. The child then reports to the owner instead of the user.
- The owner steers its children. It checks on them, unblocks them and redirects them.
- Each child moves any open PR to the owner's tracker before it settles itself.
- The owner ends each turn with the short report in "Coordinators hand off and report status".
- The owner is accountable for what is open, blocked and shipped in its project.
- The owner reports outcomes to the user after the fact. It does not ask for approval of a decision in the left column.
- For a Normal or High merge, the owner checks that CI passes and that a review ran. A reviewer thread can do the review. The worker's checks plus the owner's own read of the diff also count.

### Merge levels

Match the ceremony to the risk. The level sets who may merge.

| Level | What counts | Who merges |
|:---|:---|:---|
| Small | Only a pin bump, a lockfile, or docs. All checks pass. No other PR stacks on it. | The lane that made it merges and reports after. It needs no build thread, no review thread, and no merge go. |
| Normal | Every change that is not Small or High | The owner merges after CI passes and a review ran. It pins the head SHA. |
| High | A production deploy, a feature flag, a safety stop path, or field hardware | The user gives their word first, in the current exchange. |

- If a change fits two levels, use the higher level.
- A Small merge still pins the head with `--match-head-commit`.
- A pin bump that moves a High-level component to a new version is High, not Small.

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

The chief-of-staff bot runs these steps across all threads.

- Pin active owners.
- Snooze a thread that waits until a set date.
- A thread finishes when its work is complete and nothing remains pending, or when the user or its owner explicitly drops it.
- Never settle with an unmerged PR unless you are a child that moved the PR to your parent's tracker. Finish all other work first.
- A child, including a one-shot coordinator, reports to its parent and settles itself in the same turn. The parent owns the next step on any PR the child hands back.
- A one-shot Owner settles itself when its job is done. The chief-of-staff bot tidies anything left over.
- Snooze finished long-lived Owners until the user needs them again.
- Treat a coordinator whose latest report contains `WAITING ON:` as active, whatever the T3 badge shows. Do not settle it.
- Archive stale settled clutter.

## Checklist: name a new thread

1. Identify the repo or product the work changes. Open the thread in that T3 project.
2. Find the project owner (`Owner: <project>`). If none exists yet, keep a placeholder and still place the thread under that product. Do not title the new thread `Owner:` unless the new thread is the project or area owner itself.
3. Add an area owner only when the area has more than about five open threads. Do not create an empty area.
4. Pick one prefix from the table. Match the work.
5. Build the title with ` · ` where the format calls for a separator.
6. If there is an issue or PR number, append it at the end, such as ` #42`.
7. If the new thread is a child of an owner or an Orch, the spawner launches it with `t3_thread_launch`. The spawner picks the correct project and machine. The spawner assembles the child's opening brief.
8. If the new thread is an `Owner:` thread, the chief-of-staff bot builds its opening brief with the t3-seed-prompt skill.
9. After the thread exists, the chief-of-staff bot pins it if it is an active owner. The bot snoozes it if it waits until a set date or if it is a long-lived Owner that has finished its work.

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
| Settle a thread with open work or an unmerged PR | Finish the work first. Only a child that moved its open PR to its parent's tracker may settle before merge. |
| An owner takes over another project's threads | Coordinate with that project's owner |
| An owner asks the user to approve a Normal merge after CI and review pass | Merge with the head pinned, then report |
| Start a Build thread for a Small change | Make the change if your role permits you to write and merge. Otherwise, report it to your parent. |
| A child thread reports to the user | Start the child with a seed prompt that names its owner or Orch as the parent |
| An Orch reports to the user | The Orch reports to its owner |
| Create an "owner of owners" tier between the chief-of-staff bot and project owners | A project owner takes on area owners as more responsibility, not a higher rank |
| Keep a permanent `Orch:` thread | Rename it to `Owner: <area>` |
| A finished child waits for its parent to settle it | The child hands back its result and settles itself in the same turn |
| Launch a worktree thread and let T3 or the provider name the branch | Compute the issue branch name and pass it as `workspaceStrategy.branch` |
| Title an `Orch:` thread without a two to three word canonical slug | Name it `Orch: <area> · <slug> #123` and pass the slug to every child brief |
| Put bare `#123`, `Item X`, or `Wave N` in an Owner `WAITING ON:` report | Report pure workstream slugs at the Owner boundary and keep numbers inside Orch threads |
| An owner or Orch ends its turn as done while a child still runs | Check the children and list active work under `WAITING ON:` |
| An owner or Orch blocks in a long `t3_thread_wait` | Include `WAITING ON:` in the short report. The child's report starts the next turn |
| The chief-of-staff bot messages a thread on its own to steer it | The chief-of-staff bot messages a thread only when the user tells it to |
| An owner or Orch spawns a child as an in-run subagent or a `delegate_task` child | Launch the child as a full T3 thread with `t3_thread_launch` |

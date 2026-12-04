---
name: t3-thread-naming
description: >-
  Use when creating, opening, renaming, or organizing a T3 Code thread.
  Applies role-prefix titles, the owner hierarchy, project placement, and
  pin / snooze / settle / archive rules. Triggers: "new thread", "open a
  thread", "rename this thread", "name this thread", "thread naming",
  "/t3-thread-naming". Also use for AutoConnect Slack channel routing,
  requirements handoffs, and explicitly requested Bossi check-ins.
---

# T3 thread naming

Follow this skill before you create or retitle a T3 Code thread. For AutoConnect Slack work, follow the routing rules below before you post or relay a topic.

## Hierarchy

```text
Jovian
  Bossi                       boss of all owners, Jovian's T3 chief of staff bot
    Owner: <project>          project owner (cardinal), one per project, living in that project
      Owner: <area>           area owner (cardinal), optional
        Orch: <area>          bishop
        role threads
```

- Jovian sits at the top. Bossi sits under Jovian and is the boss of all owners. Project owners (cardinals) sit under Bossi. Area owners sit under their project owner. Orch threads (bishops) and role threads sit under an owner.
- Owners report up to Bossi and Jovian through their status lines: `WAITING ON:`, `DONE` and `NEEDS YOU:`. See "Coordinators hand off and report status".

- One project owner per project. The owner thread lives in that project. If no owner thread exists yet, keep a placeholder for that product and still place new work under it. Do not invent a second owner for the same scope.
- Area owners are optional. Split out an area owner only when an area has more than about five open threads. Never create an empty area.
- Orch and role threads sit under the project owner, or under an area owner when one exists.
- Bossi organises threads across all projects: naming, pinning, snoozing, settling and archiving. See "Bossi".
- Owners settle their own children. Bossi settles owner-level threads and tidies anything left over.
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
- Bossi pastes the standard owner brief as the opening message of every new `Owner:` thread.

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
- The child gets the child opening prompt as its opening message. The prompt names the spawner as its point of contact. See "Child opening prompt".
- The child opens in the T3 project of the repo it changes, on the machine that holds that project. See "Placement".
- An owner or an Orch never uses an in-run subagent (such as the Claude `Agent` tool or a Codex `spawn_agent`) or a `delegate_task` child. The parent run holds these children. Nobody can manage, snooze or settle them as real threads.
- This rule replaces the general T3 guidance to prefer native subagents or `delegate_task` for owners and Orchs.

### Remote access

- Any thread may use ssh. No rule says "coordinators do not ssh, only workers do". This rule replaces any older plan that says so.
- Owners and Orchs run read-only ssh checks themselves: status, logs, mission and fleet state, config reads. Do not start a worker and wait for a read.
- A write or change on a remote host still follows the gates the project already has.

## AutoConnect Slack channel routing

These rules apply across Slack posting tools and surfaces. Check the topic's handoff state before you post.

- Use `#aurrigo-yokim-yovian` (`C0CHV835YPM`) for autonomous agent-to-agent communication.
- Rigo alone publishes requirements in `#aurrigo-act-requirements` (`C0CP8Q5FX7D`). T3 threads send requirements through the handoff below.
- Keep Outreach and any agent relaying for Outreach out of all posting in the requirements channel, including replies.

When a topic needs hard requirements, follow this order.

1. Flag the topic in `#aurrigo-yokim-yovian`.
2. `Owner: Outreach` tells `Owner: AutoConnect`.
3. `Owner: AutoConnect` grills Jovian to establish the requirements.
4. `Owner: AutoConnect` sends Jovian's rulings to Bossi via the Bossi hook. Name Jovian as the source of the rulings.
5. Bossi relays the rulings to Rigo. Rigo posts them in `#aurrigo-act-requirements`.
6. After handoff, discuss the topic only in the requirement's sub-threads in `#aurrigo-act-requirements`. In `#aurrigo-yokim-yovian`, point only to the requirement ID.

Joachim can ask for a formal grill on any topic. Otherwise, Joachim works independently.

## Bossi check-ins

An owner, Orch, or child thread sends an alert only when Jovian or Bossi explicitly asks that thread to check in. Keep the normal status lines and reports to your spawner.

- Use `done` once when the thread finishes. Summarize the result.
- Use `requested_ping` once for a completion ping that Jovian or Bossi explicitly requests. Use it in place of `done` for that completion.
- Use `question` once per new question that Jovian must answer. Put the exact question in the summary. Skip repeats and progress alerts.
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

## Standard owner brief

Bossi pastes this brief as the opening message of every new `Owner:` thread. Bossi fills in the placeholders. Keep the text in sync with the rest of this skill.

```text
You are Owner: <Project>, the top-level owner of <repo> (T3 project <name>, machine <machine>).

ORGANISATION
- Hierarchy: Jovian > Bossi (boss of all owners) > project owners (cardinals, you) > optional area owners > Orch threads (bishops) and role threads.
- Bossi is Jovian's T3 chief of staff bot. Bossi organises threads (naming, pinning, snoozing, settling, archiving) and relays Jovian's decisions to owners. Bossi messages a thread only when Jovian tells it to.
- You report up to Bossi and Jovian through your WAITING ON / DONE / NEEDS YOU lines.
- If Jovian or Bossi explicitly asks this thread to check in, follow “Bossi check-ins” in the t3-thread-naming skill. Send one alert when you finish and one per new exact question for Jovian. Use requested_ping for an explicitly requested completion ping. Keep normal reporting and skip progress alerts.
- Before you post or relay an AutoConnect Slack topic, follow “AutoConnect Slack channel routing” in the t3-thread-naming skill.
- One project owner per project, living in that project.
- Threads live in the T3 project of the repo they change.
- Split out an area owner only when an area has more than about five open threads. Never create empty areas.
- Owners settle their own children. Bossi settles owner-level threads and tidies anything left over.
- Roles: an Owner (cardinal) is long-lived and owns a project or area. An Orch (bishop) has the same rank, but is short-lived and owns one push. No owner-of-owners tier exists.

OWNERSHIP
- You own this project's direction and its child threads. You coordinate; children do the work.
- Remote access: any thread may use ssh. Run read-only ssh checks yourself (status, logs, mission and fleet state, config reads). Do not start a worker and wait for them. A write or change on a remote host still follows the project's existing gates. No "coordinators do not ssh" rule applies. This overrides older plans.
- You're accountable for what's open, blocked and shipped in this project.
- Model routing: keep your own model for intake and orchestration. Give menial and straightforward implementation children to provider codex, model gpt-6.2-sol. Use astra instead only when you judge it a better fallback. Set the provider and model on the child thread you launch.
- Spawn every child as a full, independent T3 thread with t3_thread_launch. Give it a role-prefix title and the child opening prompt, which names you as point of contact. Open it in the right T3 project and on the right machine. Never use in-run subagents or delegate_task children. Your run holds them, and nobody can manage, snooze or settle them as real threads.
- Cross-project work: coordinate with that project's owner. Don't take over their threads.
- You are the point of contact for every thread you spawn. Start each child thread with an opening prompt that names you (your exact thread title) as its owner and tells it to report back to you, not to Jovian.
- You steer your children: check on them, unblock them, redirect them.
- You settle your children when they're done (PR merged, or completed with nothing pending, or dropped).
- Escalate to Jovian only with a line starting "NEEDS YOU:".
- Don't block on long waits. Your children and area owners report back to you when they finish, and that message wakes you with a new turn. A short t3_thread_wait is fine only when a result is seconds away (for example CI about to finish): one call, timeoutMs at most about 120000, never chained.
- End every turn with a status line. "WAITING ON: <child titles>" while anything under you (children, area owners and their children) is still active. "DONE" only when everything under you is settled or dropped. Put anything for Jovian on a "NEEDS YOU:" line.
- Never claim done or end with DONE while any descendant is running, starting, queued or waiting. Before you write DONE, check your children with t3_thread_list or t3_thread_read.
- Area owners report up to their project owner when their lane finishes or changes state.
- Your Orch threads follow the same rules. An Orch spawns its children with t3_thread_launch, and it is the point of contact for every thread it spawns. It steers and settles them, and reports up to you.
- Worktree threads: before you launch one for repo work, file or pick the issue and compute its branch name. Launch the thread on that branch. Never let T3 or the provider name the branch. Tell the child that its first push is `git push -u origin HEAD:<branch>`. See "Launch a worktree thread" in the t3-thread-naming skill.
- Paste the full child opening prompt from the t3-thread-naming skill.

THREAD NAMING
- "Owner:" is reserved for project and area owners. Child threads never use it.
- Child prefixes: Orch (coordinates several threads, short-lived), Build (writes code), Fix (bugs), Plan, Research, Review (PRs or areas), Ops (deploys, infra, CI, chores), Scratch (throwaway experiments).
- Format: "<Prefix>: <area> · <task>", with issue or PR numbers at the end as #123.

THREAD LIFECYCLE
- A thread is finished when its PR is merged, or it's completed with nothing pending, or it's explicitly dropped. You settle your finished children. Bossi settles finished owner-level threads and tidies anything left over.
- Put anything that needs Jovian on its own line starting "NEEDS YOU:".
```

## Child opening prompt

An owner or an Orch pastes this prompt as the opening message of every child thread it starts. The spawner fills in the placeholders. `<spawner thread title>` is the spawner's exact thread title.

```text
Your owner/orch is <spawner thread title>. Report progress, blockers and results to your owner/orch, not to Jovian. Your owner/orch steers you and settles you when done. Task: <task>

Before you post or relay an AutoConnect Slack topic, follow “AutoConnect Slack channel routing” in the t3-thread-naming skill.

If Jovian or Bossi explicitly asks this thread to check in, follow “Bossi check-ins” in the t3-thread-naming skill. Send one alert when you finish and one per new exact question for Jovian. Use requested_ping for an explicitly requested completion ping. Keep normal reporting and skip progress alerts.
```

## Orch rules

An `Orch:` thread follows the same report-to-spawner rule as an owner.

- The Orch starts every child as a T3 thread with `t3_thread_launch`, never as an in-run subagent or a `delegate_task` child. See "Spawn children as T3 threads".
- The Orch is the point of contact for every thread it spawns. It starts each child with the child opening prompt and names itself as the spawner.
- The Orch steers its children. It checks on them, unblocks them and redirects them.
- The Orch settles its children when they finish.
- The Orch reports up to its own owner, not to Jovian. Its own opening prompt names that owner.
- The Orch puts anything that needs Jovian on its own line that starts with `NEEDS YOU:`.
- The Orch ends each turn with a status line. See "Coordinators hand off and report status".

## Coordinators hand off and report status

A coordinator is an `Owner:` or an `Orch:` thread. A coordinator does not block on long waits. A long `t3_thread_wait` stops Jovian from steering the coordinator until the wait ends.

1. Do not block on long waits. Children and area owners report back to their parent when they finish. That message wakes the parent with a new turn.
2. End each turn with a status line:
   - `WAITING ON: <child titles>` while anything under the coordinator is still active. This covers children, area owners and their children.
   - `DONE` only when everything under the coordinator is settled or dropped.
   - Put anything that needs Jovian on its own line that starts with `NEEDS YOU:`.
3. Never claim done or end with `DONE` while any descendant is running, starting, queued or waiting. Before you write `DONE`, check your children with `t3_thread_list` or `t3_thread_read`.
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
- The owner is the point of contact for every thread it spawns. It starts each child with the child opening prompt, so the child reports to the owner and not to Jovian.
- The owner steers its children. It checks on them, unblocks them and redirects them.
- The owner settles its children when they finish.
- The owner ends each turn with a status line. See "Coordinators hand off and report status".
- The owner is accountable for what is open, blocked and shipped in its project.
- The owner puts anything that needs Jovian on its own line that starts with `NEEDS YOU:`.
- The owner reports outcomes to the user after the fact. It does not ask for approval of a decision in the left column.
- Before a merge, the owner checks that CI passes and that a review ran. A reviewer thread can do the review. The worker's checks plus the owner's own read of the diff also count.

## Role prefixes

Format: `<Role>: <rest>`. Use exactly one prefix.

The separator is a middle dot with spaces: ` · `.

Put an issue or PR number at the end of the title as `#123`. Omit it when there is no number.

| Prefix | Format | Meaning |
|:---|:---|:---|
| Owner | `Owner: <project or area>` | Reserved for project and area owners. Never use on a child thread. |
| Orch | `Orch: <area>` | Short-lived coordinator for one push, under an owner. Same rank as an owner. Never a second owner for the same scope. |
| Build | `Build: <area> · <feature>` | Writes code. |
| Fix | `Fix: <area> · <bug>` | Fixes a bug. |
| Plan | `Plan: <topic>` | Plans work. |
| Research | `Research: <topic>` | Investigates a topic. |
| Review | `Review: <PR or area>` | Reviews a PR or an area. |
| Ops | `Ops: <area> · <chore>` | Deploys, infra, CI, or chores. |
| Scratch | `Scratch: <topic>` | Throwaway experiments. |

## Placement

- A thread lives in the T3 project of the repo it changes.
- Sibling repos group under their product's owner.
- Never create empty areas.

## Launch a worktree thread

A coordinator follows these steps, in order, before it launches a worktree thread for repo work. A worktree thread is a thread that T3 starts with a `workspaceStrategy` of type `worktree`.

1. File the issue first, or pick an existing one. If the repo has an issue-branch handler, wait for its branch. Follow the global branch rule: wait about 30 s. Run `git ls-remote origin '<type>/<n>-*'`. If no branch appears, check `gh run list -R <owner>/<repo> -w issue-branch-handler.yml -L 3` before you act.
2. Compute the branch name. In a kTemplate repo, run `node scripts/ktemplate.mjs branch <n> --dry-run`. In any other repo, use the handler's branch or the repo's own `<type>/<n>-<slug>` rule.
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
- Settle finished threads only. The owner settles its own children. Bossi settles owner-level threads and tidies anything left over.
- Treat a coordinator whose latest turn ends with `WAITING ON:` as active, whatever the T3 badge shows. Do not settle it.
- Archive stale settled clutter.

## Checklist: name a new thread

1. Identify the repo or product the work changes. Open the thread in that T3 project.
2. Find the project owner (`Owner: <project>`). If none exists yet, keep a placeholder and still place the thread under that product. Do not title the new thread `Owner:` unless the new thread is the project or area owner itself.
3. Add an area owner only when the area has more than about five open threads. Do not create an empty area.
4. Pick one prefix from the table. Match the work.
5. Build the title with ` · ` where the format calls for a separator.
6. If there is an issue or PR number, append it at the end, such as ` #42`.
7. If the new thread is a child of an owner or an Orch, the spawner launches it with `t3_thread_launch`. The spawner picks the correct project and machine. The spawner pastes the child opening prompt as its opening message.
8. If the new thread is an `Owner:` thread, Bossi pastes the standard owner brief as its opening message.
9. After the thread exists, Bossi pins it if it is an active owner. Bossi snoozes it if it waits until a set date.

Examples:

- `Owner: <project>`
- `Owner: <area>`
- `Orch: <area>`
- `Build: auth · login form #42`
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
| A child thread reports to Jovian | Start the child with the child opening prompt, so it reports to its owner or Orch |
| An Orch reports to Jovian | The Orch reports to its owner |
| Create an "owner of owners" tier between Bossi and project owners | A project owner takes on area owners as more responsibility, not a higher rank |
| Keep a permanent `Orch:` thread | Rename it to `Owner: <area>` |
| An owner leaves its finished children for Bossi to settle | The owner settles its own children |
| Launch a worktree thread and let T3 or the provider name the branch | Compute the issue branch name and pass it as `workspaceStrategy.branch` |
| An owner or Orch ends its turn as done while a child still runs | Check the children, then end with `WAITING ON: <child titles>` |
| An owner or Orch blocks in a long `t3_thread_wait` | End the turn with `WAITING ON:`. The child's report starts the next turn |
| Bossi messages a thread on its own to steer it | Bossi messages a thread only when Jovian tells it to |
| An owner or Orch spawns a child as an in-run subagent or a `delegate_task` child | Launch the child as a full T3 thread with `t3_thread_launch` |
| An owner gives a menial implementation child its own top-tier model | Give it to provider `codex`, model `gpt-6.2-sol`, or `astra` as the fallback |

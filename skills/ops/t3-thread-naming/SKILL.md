---
name: t3-thread-naming
description: >-
  Use when creating, opening, renaming, or organizing a T3 Code thread.
  Applies role-prefix titles, the owner hierarchy, project placement, and
  pin / snooze / settle / archive rules. Triggers: "new thread", "open a
  thread", "rename this thread", "name this thread", "thread naming",
  "/t3-thread-naming".
---

# T3 thread naming

Follow this skill before you create or retitle a T3 Code thread.

## Hierarchy

```text
You
  CoS
    Owner: <project>          one per repo or project
      Owner: <area>           optional
        Orch: <area>
        role threads
```

- One project owner per repo or project. If no owner thread exists yet, keep a placeholder for that product and still place new work under it. Do not invent a second owner for the same scope.
- Area owners are optional. Add one only for a durable sub-stream that can run in parallel, or when the project owner has too much work. There is no thread-count rule for splitting.
- Orch and role threads sit under the project owner, or under an area owner when one exists.
- Owners are threads for now. They will become bots later: one bot per project, and an area bot only when that stream stays busy.

## Owner authority

An `Owner:` thread owns the decisions in its scope. It takes only the most important calls to the user. This rule applies to every agent that runs an owner thread, whatever the provider.

| The owner decides alone | The owner takes to the user |
|:---|:---|
| Merge a PR after CI passes and a review is done. Pin the head with `--match-head-commit` or `expectedHeadSha`. | A product choice or a taste choice, such as a brand or a logo |
| Answer a worker's question with the recommended option | A production deploy |
| File a follow-up issue | A real secret |
| Start a child thread (Build, Fix, Ops, or another role) | A destructive action |
| Settle a thread that is done | Anything that is costly to reverse |

- The owner does not write code. It delegates the code work to child threads.
- The owner reports outcomes to the user after the fact. It does not ask for approval of a decision in the left column.
- Before a merge, the owner checks that CI passes and that a review ran. A reviewer thread can do the review. The worker's checks plus the owner's own read of the diff also count.

## Role prefixes

Format: `<Role>: <rest>`. Use exactly one prefix.

The separator is a middle dot with spaces: ` · `.

Put an issue or PR number at the end of the title as `#123`. Omit it when there is no number.

| Prefix | Format | Meaning |
|:---|:---|:---|
| Owner | `Owner: <project or area>` | Reserved for project and area owners. Never use on a child thread. |
| Orch | `Orch: <area>` | Short-lived coordinator under an owner. Never a second owner for the same scope. |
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

## Lifecycle

- Pin active owners.
- Snooze a thread that waits until a set date.
- Settle only when the work is complete, nothing is pending, and every PR has merged (or there is no PR).
- Archive stale settled clutter.

## Checklist: name a new thread

1. Identify the repo or product the work changes. Open the thread in that T3 project.
2. Find the project owner (`Owner: <project>`). If none exists yet, keep a placeholder and still place the thread under that product. Do not title the new thread `Owner:` unless the new thread is the project or area owner itself.
3. Add an area owner only if this is a durable sub-stream that can run in parallel, or the project owner has too much work. Do not create an empty area.
4. Pick one prefix from the table. Match the work.
5. Build the title with ` · ` where the format calls for a separator.
6. If there is an issue or PR number, append it at the end, such as ` #42`.
7. After the thread exists: pin it if it is an active owner. Snooze it if it waits until a set date.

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
| Split an area because of a thread-count rule | Add an area owner only for a durable parallel stream, or overload |
| Leave an empty area | Do not create the area |
| Put the thread in a starter or notes project | Put it in the T3 project of the repo it changes |
| Settle a thread with open work or an unmerged PR | Wait until the work is complete and every PR has merged, or there is no PR |
| An owner asks the user to approve a merge after CI and review pass | Merge with the head pinned, then report |
| An owner writes the code itself | Start a Build or Fix child thread, then report the outcome |

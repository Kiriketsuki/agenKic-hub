---
name: merge-next
disable-model-invocation: true
argument-hint: "[optional: next branch name]"
description: "Squash merge the current branch into its parent, then check out the next sibling branch and merge the parent into it."
when_to_use: "Use when the user says \"merge and next\", \"merge-next\", \"done with this feature\", \"merge this and move on\", \"advance to next feature/task/phase\", \"ship this and pick up the next one\", \"wrap up this branch\", or after a council review cycle when the user is satisfied. Also use for any child-to-parent merge followed by advancing to the next sibling, such as an epic into main or a saga. Covers the full hierarchy: task -> feature -> epic -> saga -> main."
---

# merge-next

Handles the complete end-of-branch workflow: commit, push, verify PR, squash merge, advance
to next sibling (or return to parent if last).

## Branch Hierarchy

This skill works at every level of the branch hierarchy:

```
main
  saga/{n}-{slug}         (merges into main)
    epic/{n}-{slug}       (merges into saga, or main if no saga)
      feature/{n}-{slug}  (merges into epic)
        task/{n}-{slug}   (merges into feature)
```

The "parent" is always one level up. The "siblings" are branches at the same level under the
same parent.

## Workflow

Execute these steps in order. Each step has a checkpoint -- if something is wrong, stop and
ask the user before continuing.

### Step 1: Assess uncommitted work

Run `git status` and `git diff --stat`. If the tree has uncommitted changes:

- **Spec lifecycle check**: if the branch implemented a spec that sits in `docs/specs/todo/`,
  `git mv` it to `docs/specs/done/` and include the move in the final commit (see the repo's
  `docs/specs/README.md`).

- Group changes by logical unit of work (e.g., separate a bug fix from a feature addition)
- For each group, stage the relevant files and create a commit with a conventional commit
  message that reflects what that group does
- Use the branch name and any linked issue/PR for context when writing commit messages
- If all changes belong together, a single commit is fine

If everything is already committed, skip to Step 2.

### Step 2: Push to remote

Run `git push`. If the branch has no upstream, use `git push -u origin HEAD`.

### Step 3: Find or create the PR

Check for an existing PR:
```bash
gh pr view --json number,title,baseRefName,isDraft,url 2>/dev/null
```

**If no PR exists:** Create a draft PR. Determine the parent branch (see "Parent Detection" below),
then create the PR with `gh pr create --draft` targeting the parent as base. Use conventional commit
format for the title (e.g., `feat: Trip overview navigation`).

**If a PR exists:** Verify its base branch matches the expected parent. If it does not, warn
the user -- this likely means the workflow auto-created the PR with a wrong base or someone renamed the parent. Offer to update it with `gh pr edit --base <correct-parent>`.

### Step 4: Mark PR ready and squash merge

If the PR is still a draft:
```bash
gh pr ready <number>
```

Then squash merge:
```bash
gh pr merge <number> --squash --match-head-commit <head-sha>
```

The hook does not gate this merge. Run it only after the user gave the go for this PR, or an orchestrator merge order named the exact head.

After merge, delete the remote branch if GitHub did not auto-delete it:
```bash
git push origin --delete <branch-name>
```

### Step 5: Advance to next sibling or return to parent

Determine whether there are remaining siblings (see "Sibling Detection" below).

**If there is a next sibling:**
1. Report which sibling comes next and any others remaining
2. Check out the next sibling branch:
   ```bash
   git fetch origin
   git checkout <next-sibling-branch>
   ```
3. Merge the parent into the sibling branch to pick up merged work.
   The later squash merge drops this merge commit:
   ```bash
   git merge --no-edit origin/<parent-branch>
   git push
   ```
4. Report: "Checked out `<branch>`. Merged `<parent>` into it. Ready to work."

**If this was the last sibling:**
1. Report: "That was the last child of `<parent>`. Checking out parent."
2. Check out the parent branch:
   ```bash
   git fetch origin
   git checkout <parent-branch>
   git pull
   ```
3. If the parent is itself a child (e.g., an epic under a saga), mention this.
   The user can run `/merge-next` again to merge the parent upward.

## Parent Detection

Determine the parent branch using these methods in priority order:

### Method 1: PR base branch
If a PR already exists for the current branch, its base branch IS the parent:
```bash
gh pr view --json baseRefName -q '.baseRefName'
```

### Method 2: GitHub issue tracking
Extract the issue number from the branch name (the first number after the prefix slash).
Query GitHub for the parent issue:
```bash
gh api graphql -f query='
  query($owner: String!, $repo: String!, $number: Int!) {
    repository(owner: $owner, name: $repo) {
      issue(number: $number) {
        trackedInIssues(first: 1) {
          nodes { number title labels(first: 10) { nodes { name } } }
        }
      }
    }
  }
' -f owner='{owner}' -f repo='{repo}' -F number=<issue-number>
```

From the parent issue, derive the parent branch name: `{parent-prefix}/{parent-number}-{slug}`.
Verify it exists on the remote before using it.

### Method 3: Branch type hierarchy fallback
If methods 1 and 2 fail, infer from the branch type:
- `task/*` -> look for a `feature/*` or `epic/*` branch that shares the prefix
- `feature/*` -> look for an `epic/*` branch
- `epic/*` -> look for a `saga/*` branch, or default to `main`
- `saga/*` -> always `main`

### Method 4: Ask the user
If none of the above produces a confident answer, ask.

## Sibling Detection

Find branches at the same level under the same parent, ordered by issue number.

### Step A: Identify the parent issue
Use the same GitHub `trackedInIssues` query from Parent Detection.

### Step B: Find all children of that parent
Query for issues that track the parent (i.e., the parent's sub-issues):
```bash
gh api graphql -f query='
  query($owner: String!, $repo: String!, $number: Int!) {
    repository(owner: $owner, name: $repo) {
      issue(number: $number) {
        trackedBy(first: 50) {
          nodes { number title state labels(first: 5) { nodes { name } } }
        }
      }
    }
  }
' -f owner='{owner}' -f repo='{repo}' -F number=<parent-issue-number>
```

### Step C: Filter and order
- Filter to issues at the same type level (if current is `feature`, only look at `feature` siblings)
- Filter to OPEN issues (closed ones are already done)
- Sort by issue number ascending
- The "next" sibling is the one with the lowest issue number that is still open and has a
  branch on the remote

### Step D: Cross-reference with specs (optional)
If a `specs.md` or similar planning doc exists in the repo root or a `docs/` folder, check it.
See whether it defines an explicit ordering (e.g., F2.1 before F2.2). Use this to confirm or
override the issue-number ordering.

### Step E: Present choices
If there are multiple remaining siblings, show the user a numbered list and let them pick.
If there is only one, proceed automatically. If there are none, this is the last child.

## Edge Cases

**Merge conflicts in the parent merge:** If the parent merge produces conflicts, stop and
report them. Do not auto-resolve. The user needs to handle these manually or with a
dedicated conflict resolution pass.

**Branch does not exist on remote:** If the next sibling's branch does not exist on the remote
yet, report this. Suggest the user create the issue/branch first. The issue-branch-handler
workflow creates it automatically when someone labels the issue.

**Multiple PRs for the same branch:** Use the most recent open one. Warn if there are multiple.

**Current branch is main/saga with no parent:** This skill does not apply -- inform the user
that they are already at the top level.

**Dirty working tree before the parent merge:** Stash changes before merging, then pop after. Warn the
user that you reapplied the stashed changes.

## What NOT to do

- Merge only when the user has given the go for this PR, or an orchestrator merge order names the exact head. Use `--match-head-commit`. The hook does not gate this.
- Do not force-push any branch. Merge the parent instead of a rebase.
- Do not delete local branches without asking. Delete only remote branches after merge.
- Do not skip the parent merge step. It pulls in previously merged sibling work.
- Do not create issues or branches for work that does not exist yet

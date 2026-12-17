# Code Review Guide

Read this guide before posting findings on a pull request. Focus on real defects and broken invariants, not style nits.

## Skip CI-covered checks

CI and `scripts/check.sh` already verify pytest suites, Node tests, ShellCheck, `SKILL.md` frontmatter, `$digit` placeholders, `kilint` rules, and internal-text patterns. Do not spend review turns re-running or reporting style issues covered by CI unless an automated check itself is broken or bypassed.

## Review standards

- Read the full PR diff and neighboring code before reporting.
- Cite `file:line`, the concrete defect, and a failure scenario for every finding.
- Include proof on each finding (`reproduced by: <command>` or `not reproduced`).
- Mark whether the PR introduced the issue (`introduced by this PR: yes` or `no`). Do not block merge on pre-existing defects.
- Cap non-blocking nits at 5. End with a clear verdict (`merge go` or `changes needed`) on the exact head SHA.

## What blocks merge

- **Safety hooks failing open**: `PreToolUse` guards (`agent-guard`, auth, branch, Slack, or precommit checks) that silently exit `0` when dependencies or inputs fail.
- **Fail-open adapters crashing**: `SessionStart`, `PreInvocation`, or Antigravity adapters that exit non-zero, emit non-JSON stdout, or hang on bad bytes, missing targets, or subprocess timeouts.
- **Stop-hook infinite loops**: `Stop` hooks that block without honoring `stop_hook_active` or `continuationActive`.
- **Cross-platform or symlink drift**: Scripts that break Windows/Linux parity, overwrite non-symlink user files in `setup/`, or leave harness configs out of sync.
- **Stale seed examples or leaked internals**: Changes to `t3-seed-prompt` without regenerating `examples/`, leaked secrets, or work-internal names or paths in tracked files or commit messages.
- **Acceptance-test dilution**: Weakened assertions, added skips, mocked-out core behavior, or deleted checks written only to make tests pass.

# Claude Code Hooks

Hooks are shell commands the harness runs around tool calls. They give you deterministic guard rails that do not depend on the model remembering an instruction.

The ported hook scripts live under `harnesses/claude-code/hooks/`, with cross-harness adapters under `harnesses/codex/hooks/` and `harnesses/antigravity/hooks/`.

## Events

| Event | When it fires | Typical use |
|:---|:---|:---|
| `PreToolUse` | Before a tool call runs | Validate, warn, or block the call |
| `PostToolUse` | After a tool call completes | Check syntax, format, track Playwright sessions |
| `SessionStart` | When a session begins | Environment health checks, KIMemory index loading |
| `Stop` | When the agent finishes a turn | Final verification gate, cleanup |

## Mechanics

- Hooks live in `~/.claude/settings.json` under the `hooks` key. Each entry names an event, a matcher, and one or more commands.
- The **matcher** is a regex against the tool name. `"Bash"` matches Bash calls. `"Edit|Write"` matches both file-write tools. An empty matcher matches every tool.
- A handler `if` rule (such as `"if": "Bash(git commit *)"`) scopes a hook to matching subcommands inside compound Bash calls.
- The hook receives the tool call as **JSON on stdin**. A Bash hook reads `.tool_input.command` with `jq`. A file hook reads `.tool_input.file_path`.
- **Exit code 2 blocks the tool call.** Write the reason to stderr. The harness shows stderr to the model, which can then retry correctly.
- **Exit code 0 lets the call proceed.** Plain stdout on exit 0 goes only to the debug log for `PreToolUse` and `PostToolUse`. Print JSON with `hookSpecificOutput.additionalContext` when the model needs to read a hint (`SessionStart` stdout is the exception and reaches context directly).
- A `SessionStart` hook must never exit non-zero. It reports, it does not gate.

## The absolute-path rule

Hook subprocesses run in a non-interactive shell. They do not load your `.zshrc`, so lazy-loaded tools such as an NVM-managed `node` are not on `PATH`, and `~` expansion is unreliable in some contexts. Two rules:

1. Reference every hook script by absolute path in `settings.json`. Use `$HOME/.claude/hooks/script.sh`, not `~/.claude/hooks/script.sh`.
2. Inside a hook script, call binaries by absolute path when the tool is not in a standard system location.

## Wiring in settings.json

See `harnesses/claude-code/settings.hooks.example.json` for the complete wiring fragment. Below is a minimal slice:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "if": "Bash(git push *)",
            "command": "bash \"$HOME/.claude/hooks/pre-push-auth.sh\""
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "bash \"$HOME/.claude/hooks/python-syntax-check.sh\""
          }
        ]
      }
    ],
    "SessionStart": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "bash \"$HOME/.claude/hooks/preflight-check.sh\""
          }
        ]
      }
    ]
  }
}
```

## Example ported hooks

- **Guard rail: naming enforcement** (`gh-check-before-create.sh`, `PreToolUse`, matcher `Bash`). Reads `.cwd` from hook input and enforces branch names (`<type>/<issue>-<kebab-description>`) and PR title rules in repos with `issue-branch-handler`. Blocks draft PR merges with exit 2.
- **Guard rail: pre-commit lint** (`lint-precommit.sh`, `PreToolUse`, matcher `Bash`). Intercepts `git commit`, runs the project linter, never edits files itself, and exits 2 with stderr output on failure.
- **Guard rail: large file check** (`large-file-check.sh`, `PreToolUse`, matcher `Bash`). Blocks `git commit` when the working tree contains files over 100 MB.
- **Auth safety: push identity** (`pre-push-auth.sh`, `PreToolUse`, matcher `Bash`). Intercepts `git push`, inspects the remote owner from `.cwd` offline, and exits 2 with a `GH_TOKEN` command when the active `gh` account differs.
- **Suggestion nudge: agent routing** (`agent-route-suggest.sh`, `PreToolUse`, matcher `Agent`). Emits `additionalContext` suggesting `agent-route` when the caller omits `subagent_type`.
- **Correctness: Python syntax check** (`python-syntax-check.sh`, `PostToolUse`, matcher `Edit|Write`). Parses edited `.py` files with Python `ast` without writing `__pycache__`, and exits 2 on syntax errors.
- **Playwright process cleanup** (`playwright-reaper.sh`, `PostToolUse` / `SessionStart` / `Stop`). Tracks Playwright calls and sweeps orphan Playwright browsers after idle timeout.
- **Verification gate** (`stop-verify-gate.sh`, `Stop`). Runs `.claude/verify.sh` when present and blocks stop on failure, allowing a second consecutive try (`stop_hook_active`) so it never loops.
- **Health check** (`preflight-check.sh`, `SessionStart`). Prints `[PREFLIGHT]` warnings for lock files, `node` availability, and stale `.git/index.lock` files, always exiting 0.

## Installation

1. Run `./setup/setup.sh` and select `harness-claude-code` (or `harness-codex` for Codex wrappers), or copy `harnesses/claude-code/hooks/*.sh` into `~/.claude/hooks/`:

   ```bash
   mkdir -p ~/.claude/hooks
   cp harnesses/claude-code/hooks/*.sh ~/.claude/hooks/
   chmod +x ~/.claude/hooks/*.sh
   ```

2. Edit `pre-push-auth.sh` to add your remote-owner-to-account mapping, or omit it if you use a single GitHub account.
3. Merge the entries from `harnesses/claude-code/settings.hooks.example.json` into `~/.claude/settings.json`.
4. Restart Claude Code so hooks load at session start.

For Codex CLI hook wrappers, check `harnesses/codex/hooks/`. For Antigravity (`agy`) JSON hook wrapping, check `harnesses/antigravity/README.md`.

The scripts require `bash`, `jq`, and `git`. On Windows, Claude Code runs hooks under Git Bash, so the same scripts work unchanged.

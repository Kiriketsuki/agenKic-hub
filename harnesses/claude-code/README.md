# Claude Code

Config target: `~/.claude/` (all platforms).

Contents:

| File / dir | Purpose |
|:---|:---|
| `hooks/` | Ported PreToolUse / PostToolUse / SessionStart hook scripts |
| `settings.hooks.example.json` | Settings fragment that wires the hooks above into `~/.claude/settings.json` |
| `settings.json.tmpl` | (planned) Shared settings: statusline command, model defaults |
| `agents/` | (planned) Custom subagent definitions |
| `rules/` | (planned) Shareable rules files loaded via CLAUDE.md includes |

Ported hooks:

| Hook | Event | What it does |
|:---|:---|:---|
| `gh-check-before-create.sh` | PreToolUse (Bash, `if: Bash(git *)` with `git`, `if: Bash(gh *)` with `gh`) | Enforces branch, commit, PR, and issue naming. Reads `.cwd` from hook input. Blocks draft PR merges. Prompts before merge only with `AGENKIC_MERGE_GATE=ask` |
| `pre-push-auth.sh` | PreToolUse (Bash, `if: Bash(git push *)`) | Checks offline that `GH_TOKEN` or the active `gh` account matches the remote owner before push. Reads `.cwd` from hook input. Blocks mismatched pushes and fails closed when `jq` is missing |
| `lint-precommit.sh` | PreToolUse (Bash, `if: Bash(git commit *)`) | Runs the project linter before `git commit`. Checks only. It never edits or stages files. It prints the fix command on stderr and blocks on errors |
| `large-file-check.sh` | PreToolUse (Bash, `if: Bash(git commit *)`) | Blocks commits when the tree carries files over 100MB. Uses one `stat` pass |
| `agent-route-suggest.sh` | PreToolUse (Agent) | Adds a soft `additionalContext` note about subagent type. Stores one cooldown file per `session_id` in `$XDG_RUNTIME_DIR` |
| `preflight-check.sh` | SessionStart | Environment health report: package-manager locks, node path, git locks. Prints warnings only |
| `python-syntax-check.sh` | PostToolUse (Edit\|Write) | Parses edited `.py` files with `ast`. Writes no `__pycache__`. Reports syntax errors on stderr |
| `stop-verify-gate.sh` | Stop | Runs the executable `.claude/verify.sh` of the project, if one exists. On failure it blocks the stop and returns the tail of the output. On the second try (`stop_hook_active`) it allows the stop and adds a `systemMessage`. With no `verify.sh` it does nothing |
| `playwright-reaper.sh` | PostToolUse (`mcp__.*playwright.*`), Stop, SessionStart | `mark` records the last Playwright call of the session. `sweep` starts one background pass, at most once a minute. The pass ends orphan Playwright MCP servers and closes a browser that its session has not used for 10 minutes. The server stays up and opens a new browser on the next call. Log: `$XDG_RUNTIME_DIR/pw-reaper/reaper.log` |

Output rules for PreToolUse and PostToolUse hooks: stdout on exit 0 reaches only the debug log.
Claude never sees it. A hook that blocks writes its reason to stderr and exits 2. A hook that
adds a soft note prints `hookSpecificOutput.additionalContext` JSON on stdout and exits 0.

Failure rules: a safety hook (`pre-push-auth.sh`, `lint-precommit.sh`, `large-file-check.sh`)
exits 2 with a stderr message when `jq` is missing. A suggestion or check hook exits 0 silently.

The `if` field in the settings example holds one permission rule. Claude Code checks it
against each subcommand of a compound command, so the hook skips every other Bash call.

Removed hooks: `submodule-check.sh` ran `git submodule update --remote` and moved pinned
submodules. `explore-suggest.sh` promoted a code-graph tool that the user can disable.

See `docs/patterns/hooks.md` for the design walkthrough and installation steps.

The skills live at the repo root under `skills/` and install separately via `skills-*` components. Statusline scripts live in the companion `chrysaki-claude` repo and install via `ext-statusline`, while `config/statusline/README.md` holds a pointer only.

Install status: `./setup/setup.sh` (`harness-claude-code`) installs `hooks/` and `settings.hooks.example.json` into `~/.claude/`. Merge `settings.hooks.example.json` into `~/.claude/settings.json` to enable the hooks. Source of truth today: the author's Linux machine (`~/.claude/`). See `docs/setup/harnesses.md` and `docs/setup/install.md` for details.

# Codex hook wrappers

Codex runs the shared Claude Code hook scripts through these wrappers. Codex
parses non-empty hook stdout as JSON, so the wrappers convert plain-text output.

| File | Event |
|:---|:---|
| `normalize-command-hook.sh` | PreToolUse on shell commands |
| `normalize-edit-hook.sh` | PostToolUse on edits and patches |
| `normalize-lifecycle-hook.sh` | SessionStart and Stop |
| `codex-hook-adapter.py` | Shared Python adapter behind the three wrappers |

`~/.codex/hooks.json` names a wrapper and a target script, for example:
`bash "$HOME/.codex/hooks/normalize-lifecycle-hook.sh" SessionStart "$HOME/.local/bin/kioku-hook"`.

The adapter sets `CODEX_VAULT_ROOT` from the environment, or walks up to the
first parent directory that holds `CODEX_VAULT_MARKER` (default `.obsidian`).
Set `CODEX_VAULT_ROOT` to override discovery, or set `CODEX_VAULT_MARKER` to
match a different workspace marker. Codex skips a new hook until you trust it
with `/hooks` in the Codex TUI.

`setup.sh` installs these files into `~/.codex/hooks/`, without `tests/`. It skips the
component when `~/.codex` or `~/.codex/hooks` is a link, so it never writes into the
tree a link points at. Pass `--force` to write through the link.

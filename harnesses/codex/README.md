# Codex CLI

Config target: `~/.codex/` (all platforms).

Expected contents once ported:

| File | Purpose |
|:---|:---|
| `config.toml.tmpl` | Model, approval policy, sandbox settings |
| `AGENTS.md` | Shared agent instructions |

Ported now:

| Path | Purpose |
|:---|:---|
| `hooks/` | Wrappers that run the shared Claude Code hooks under Codex. See `hooks/README.md` |

`config.toml.tmpl` and `AGENTS.md` are not ported yet. Source of truth: the author's Linux machine.

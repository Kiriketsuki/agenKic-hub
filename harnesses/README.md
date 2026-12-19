# Harnesses

Per-harness setup for six agent runtimes plus shared hook adapters, alongside guides for Grok Build and T3 Code.

| Harness | Directory | Config target | Status |
|:---|:---|:---|:---|
| Claude Code | `claude-code/` | `~/.claude/` (all platforms) | Ported hooks and `settings.hooks.example.json` (`harness-claude-code`) |
| Codex CLI | `codex/` | `~/.codex/` (all platforms) | Ported hook wrappers in `codex/hooks/` (`harness-codex`) |
| Antigravity (`agy`) | `antigravity/` | `~/.gemini/config/` and `~/.local/bin/` | Ported `agy-hook-adapter.py` and `hooks.example.json` (manual install) |
| OpenCode | `opencode/` | `~/.config/opencode/` (Linux/macOS), `%APPDATA%\opencode\` (Windows) | Scaffold (`harness-opencode`) |
| Pi | `pi/` | `~/.config/pi/` (provisional `harness-pi` target) | Scaffold (`harness-pi`) |
| Hermes | `hermes/` | `~/.config/hermes/` (provisional `harness-hermes` target) | Scaffold (`harness-hermes`) |
| Shared adapters | `shared/` | Invoked by Claude Code and Codex wrappers | Ported shared hooks |

Only `harness-claude-code` and `harness-codex` install files today. The `harness-opencode`, `harness-pi`, and `harness-hermes` manifests stay no-ops until real config templates land. Antigravity has no component manifest yet. See [docs/setup/harnesses.md](../docs/setup/harnesses.md) for wiring steps.

## Grok Build compatibility

Grok Build (`grok` CLI and TUI) uses `~/.grok/` natively and auto-discovers `~/.claude/skills/`, `AGENTS.md`, and `CLAUDE.md`. Read [docs/tips/connecting-grok.md](../docs/tips/connecting-grok.md) for setup inside T3 Code or standalone, OAuth vs API keys, and hook deduplication.

## T3 Code control plane

T3 Code connects Claude Code, Codex CLI, Antigravity, Grok Build, OpenCode, and Pi in one desktop, web, and mobile UI. Read [docs/tips/t3-code-setup.md](../docs/tips/t3-code-setup.md) for canonical host setup, Tailscale routing, and multi-account Claude wiring.

## Adding a harness

1. Create `harnesses/<name>/` with a README that states the config target path per OS.
2. Add templates for any file that carries user-specific values. Use `{{variable}}` placeholders and document each variable in `setup/answers.example.yml`.
3. Register the component in `setup/components/`.

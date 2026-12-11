# Harnesses

Per-harness setup for the six agent runtimes this hub supports, plus guides for Grok Build and the T3 Code control plane.

| Harness | Directory | Config target | Status |
|:---|:---|:---|:---|
| Claude Code | `claude-code/` | `~/.claude/` | Ported hooks and `settings.hooks.example.json` |
| Codex CLI | `codex/` | `~/.codex/` | Ported hook wrappers in `codex/hooks/` |
| Antigravity (`agy`) | `antigravity/` | `~/.gemini/config/` | Ported `agy-hook-adapter.py` and `hooks.example.json` |
| OpenCode | `opencode/` | `~/.config/opencode/` | Scaffold |
| Pi | `pi/` | Documented when config lands | Scaffold |
| Hermes | `hermes/` | Documented when config lands | Scaffold |

## Grok Build compatibility

Grok Build (`grok` CLI and TUI) uses `~/.grok/` natively and auto-discovers `~/.claude/skills/`, `AGENTS.md`, and `CLAUDE.md`. Read [docs/tips/connecting-grok.md](../docs/tips/connecting-grok.md) for setup inside T3 Code or standalone, OAuth vs API keys, and hook deduplication.

## T3 Code control plane

T3 Code connects Claude Code, Codex CLI, Antigravity, Grok Build, OpenCode, and Pi in one desktop, web, and mobile UI. Read [docs/tips/t3-code-setup.md](../docs/tips/t3-code-setup.md) for canonical host setup, Tailscale routing, and multi-account Claude wiring.

## Adding a harness

1. Create `harnesses/<name>/` with a README that states the config target path per OS.
2. Add templates for any file that carries user-specific values. Use `{{variable}}` placeholders and document each variable in `setup/answers.example.yml`.
3. Register the component in `setup/components/`.

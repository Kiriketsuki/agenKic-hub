# Harnesses

The `harnesses/` directory holds shareable configuration for six agent runtimes. Each subdirectory carries the hooks, adapters, or wiring notes for one harness. The setup scripts install these or document the manual symlink steps.

| Harness | Directory | Config target | Status |
|:---|:---|:---|:---|
| Claude Code | `harnesses/claude-code/` | `~/.claude/` (all platforms) | Ported hooks and `settings.hooks.example.json` |
| Codex CLI | `harnesses/codex/` | `~/.codex/` (all platforms) | Ported hook wrappers for shared hooks |
| Antigravity (`agy`) | `harnesses/antigravity/` | `~/.gemini/config/` and `~/.local/bin/` | Ported `agy-hook-adapter.py` and `hooks.example.json` |
| OpenCode | `harnesses/opencode/` | `~/.config/opencode/` (Linux/macOS), `%APPDATA%\opencode\` (Windows) | Scaffold (`harness-opencode`) |
| Pi | `harnesses/pi/` | `~/.config/pi/` (provisional `harness-pi` target) | Scaffold (`harness-pi`) |
| Hermes | `harnesses/hermes/` | `~/.config/hermes/` (provisional `harness-hermes` target) | Scaffold (`harness-hermes`) |
| Shared adapters | `harnesses/shared/` | Invoked by Claude Code and Codex wrappers | Ported shared hooks |

## Claude Code

The primary harness. Landed and planned contents:

| File / dir | Status | Purpose |
|:---|:---|:---|
| `hooks/` | Landed | Guard-rail, auth-safety, lint, syntax-check, stop-gate, and preflight hook scripts |
| `settings.hooks.example.json` | Landed | Settings fragment that wires the ported hooks into `~/.claude/settings.json` |
| `settings.json.tmpl` | Planned | Shared settings: statusline command and model defaults |
| `agents/` | Planned | Custom subagent definitions |
| `rules/` | Planned | Shareable rules files loaded via `CLAUDE.md` includes |

The skills live at the repo root under `skills/` and install via `skills-*` components. Statusline scripts live in the companion `chrysaki-claude` repo via `ext-statusline`.

## Codex CLI

| File / dir | Status | Purpose |
|:---|:---|:---|
| `hooks/` | Landed | Wrappers that run the shared Claude Code hooks under Codex (`~/.codex/hooks/`) |
| `config.toml.tmpl` | Planned | Model, approval policy, and sandbox settings |
| `AGENTS.md` | Planned | Shared agent instructions |

Install Codex ops skills into `~/.agents/skills/` using the `skills-ops-codex` component.

## Antigravity (`agy`)

Config root is `~/.gemini/config/`:

| File | Status | Purpose |
|:---|:---|:---|
| `hooks/agy-hook-adapter.py` | Landed | Runs a plain-text hook script and wraps its stdout as `injectSteps` |
| `hooks.example.json` | Landed | Global `hooks.json` example that adds the KIMemory index at session start |

Install Antigravity ops skills into `~/.gemini/config/skills/` using `skills-ops-agy`. Wire `harnesses/antigravity/` hooks manually (`agy-hook-adapter.py` has no `setup/components/` manifest yet). `hooks.example.json` invokes `~/.local/bin/sim-hook`, so follow [Shared memory with sim (KIMemory)](../tools/sim.md) before enabling it.

## OpenCode, Pi, and Hermes

Scaffolds only for now. Each README gains a file table when its first real config lands.

## Grok Build compatibility

Grok Build (`grok`) uses `~/.grok/` natively and auto-discovers `~/.claude/skills/`, `AGENTS.md`, and `CLAUDE.md`. See [Connecting Grok Build](../tips/connecting-grok.md) for standalone CLI setup, T3 Code wiring, and avoiding duplicate hooks.

## T3 Code (control plane)

T3 Code (`https://t3.codes`) hosts Claude Code, Codex CLI, Antigravity, Grok Build, OpenCode, and Pi behind one UI across desktop, web, and mobile. See [Setting up T3 Code](../tips/t3-code-setup.md) for host service setup, Tailscale routing, and multi-account provider wiring.

## Adding a harness

1. Create `harnesses/<name>/` with a README that states the config target path per OS.
2. Add templates for any file that carries user-specific values. Use `{{variable}}` placeholders and document each variable in `setup/answers.example.yml`.
3. Register the component in `setup/components/`.

# Connecting Grok Build

Grok Build is xAI's terminal and coding agent harness (`grok` CLI and TUI, unified with the Cursor agent runtime). It connects directly inside T3 Code or runs standalone in your terminal, and it discovers skills and memory files from this hub automatically.

## Execution modes

| Mode | Command or surface | Use case |
|:---|:---|:---|
| T3 Code provider | **Settings > Providers > Grok Build** | Managed GUI threads, diffs, and remote mobile control |
| Interactive TUI | `grok` | Full-screen terminal sessions with mouse support and plan review |
| Headless CLI | `grok -p "<task>"` | Scripted one-shot tasks and CI pipelines |
| ACP stdio server | `grok agent stdio` | JSON-RPC integration inside editors and ACP harnesses |

## Option 1: Connecting Grok Build inside T3 Code

Inside T3 Code, Grok Build can appear under the internal driver ID `cursor` while the interface labels it **Grok Build**.

### Prerequisites

- Node.js 22.13 or newer on the T3 host machine.
- A paid Grok Build, SuperGrok, or X Premium+ subscription, or an API key (`CURSOR_API_KEY` or `XAI_API_KEY`).

### Connect with browser sign-in

1. Open **Settings > Providers** in T3 Code and select the target environment.
2. Locate **Grok Build** and enable the provider toggle.
3. Click **Sign in** and complete the browser OAuth flow with your subscription account.
4. Open a project, start a new thread, and pick **Grok Build** from the model selector.

Each Grok Build instance inside T3 Code keeps its own login state separate from the terminal CLI and desktop app.

### Override with an API key

Set `CURSOR_API_KEY` (or `XAI_API_KEY` when targeting xAI endpoints directly) in the provider's **Environment variables** panel inside T3 Code. An explicit API key overrides browser sign-in, which avoids subscription weekly quota limits on heavy runs.

### Verify the connection

Run a small prompt in a test thread to confirm text streaming, plan steps, and file tools. Check your remaining allowance under **Usage > Limits** in T3 Code.

## Option 2: Standalone Grok Build CLI

### Install the CLI

Install on macOS, Linux, or WSL:

```bash
curl -fsSL https://x.ai/cli/unified/install.sh | bash
```

You can also use the product installer `curl -fsSL https://grok.com/product/build/install.sh | bash`. On Windows PowerShell, run:

```powershell
irm https://x.ai/cli/unified/install.ps1 | iex
```

### Authenticate

| Auth method | Command or variable | Best for |
|:---|:---|:---|
| Browser OAuth | `grok login` | Local workstations with a SuperGrok or X Premium+ plan (cached in `~/.grok/auth.json`) |
| Device code | `grok login --device-auth` | SSH hosts and headless machines without a local browser |
| Metered API key | `export XAI_API_KEY="xai-..."` | CI jobs, automation, and pay-as-you-go overflow |
| SDK compatibility key | `export CURSOR_API_KEY="..."` | Scripts using `@cursor/sdk` or `cursor-sdk` |

Never commit API keys to git or place them inside installer profile YAML files. Launch an interactive session inside any repository with `grok`, or verify headless mode with `grok -p "summarize git status"`.

## Sharing agenKic-hub skills, memory, MCP, and hooks

Grok Build reads native paths under `~/.grok/` and `<project>/.grok/`, and it maintains drop-in compatibility with Claude Code and `AGENTS.md` conventions.

| Hub asset | How Grok Build loads it | Action needed |
|:---|:---|:---|
| Skills (`SKILL.md`) | Reads `~/.grok/skills/` and `<project>/.grok/skills/`, and auto-discovers `~/.claude/skills/` and `.claude/skills/` | None if you already installed hub skills for Claude Code. Otherwise symlink skill folders into `~/.grok/skills/` |
| Project memory | Loads `AGENTS.md`, `AGENT.md`, and `CLAUDE.md`, plus `.grok/rules/` and `.claude/rules/` | Keep one canonical `AGENTS.md` or `CLAUDE.md` per repository |
| Shared memory (`sim`) | Reads KIMemory via CLI or session hooks when configured | Install `tools/sim/` and point `KIMEMORY_DIR` at your data repo |
| MCP servers | Reads `~/.grok/config.toml` and `grok mcp` entries | Manage with `grok mcp add`, `grok mcp list`, and `grok mcp doctor` |
| Lifecycle hooks | Reads `~/.grok/hooks/*.json` and `<project>/.grok/hooks/*.json` (`PreToolUse`, `PostToolUse`, `PostToolUseFailure`) | Audit active Claude hooks before mirroring them (see warning below) |

### Watch out for double-firing hooks

Grok Build can read compatible hook definitions from Claude Code alongside `~/.grok/hooks/*.json`. Audit active hooks before copying `~/.claude/settings.json` hook entries into `~/.grok/hooks/`, or pre-commit checks and notifications will fire twice.

## ACP editors and orchestration

To attach Grok Build to an Agent Client Protocol (ACP) client such as Zed or a custom orchestrator, launch it over JSON-RPC stdio:

```bash
grok agent stdio
```

## Cloud automations and chief-of-staff bots

Distinguish Grok Build as a **coding provider** from a **cloud Grok Build Automation bot**:

- **Coding provider**: Runs inside a T3 Code thread (**Settings > Providers > Grok Build**) or locally via `grok`, `grok -p`, and `grok agent stdio` to read and edit repository files.
- **Cloud automation bot**: Runs in the Grok Build (Cursor) cloud dashboard, connects to your T3 Code host over Remote MCP (`https://<address>/mcp`), and coordinates `Owner` threads without writing code directly.

See [Setting up a Grok Bot Chief of Staff](grok-bot-setup.md) to connect a cloud automation to T3 Code over Remote MCP. That guide also covers authenticated webhook alerts from running threads.

## Subscription vs API key trade-offs

| Dimension | Subscription OAuth (`Sign in` / `grok login`) | API key (`XAI_API_KEY` / `CURSOR_API_KEY`) |
|:---|:---|:---|
| Billing | Covered by SuperGrok or X Premium+ plan | Metered per token |
| Quota behavior | Weekly usage cap shared across sessions | Pay-as-you-go rate limits |
| Headless / CI | Requires interactive or device-code login first | Works directly from environment variables |

## Troubleshooting

- **Binary missing on a remote T3 host**: Run `sh -lc 'command -v grok'` on the host and make sure the install directory is on your non-interactive login `PATH` or in `~/.t3/service.env`.
- **Stale OAuth session in T3 Code**: Open **Settings > Providers > Grok Build**, sign out, and sign in again to refresh the isolated instance token.
- **API key overriding subscription**: Unset `XAI_API_KEY` and `CURSOR_API_KEY` in your shell or T3 provider environment if you intend to bill against your subscription plan.
- **Windows sandboxing**: Check T3 Code provider permissions carefully on Windows, because fallback runs there may operate without native filesystem sandboxing.

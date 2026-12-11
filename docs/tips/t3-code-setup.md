# Setting up T3 Code

T3 Code (`https://t3.codes`) is a multi-agent control plane across desktop, web (`app.t3.codes`), and mobile apps. It runs Claude Code, Codex CLI, Antigravity (`agy`), Grok Build, OpenCode, and Pi behind one interface using your existing subscriptions.

## Recommended topology

Run one canonical host machine where your repositories, hooks, skills, MCP servers, and CLI runtimes live. Keep other devices as thin clients with their local agent environment turned off so threads never start on the wrong operating system.

| Machine | Role | What runs there |
|:---|:---|:---|
| Primary host (Linux or macOS) | Canonical server | The `t3` background service, agent CLIs, hooks, skills, MCP servers, and repos |
| Secondary desktop (Windows, macOS, or Linux) | Thin client | The T3 Code desktop app connected through T3 Connect or Tailscale |
| Phone or tablet | Mobile client | The T3 Code mobile app connected through T3 Connect or Tailscale |

## Host setup

### 1. Install the CLI and desktop app

Install the `t3` CLI on your host machine:

```bash
curl -fsSL https://t3.codes/install.sh | sh
```

Install the desktop app using your OS package manager (`winget install T3Tools.T3Code` on Windows, `t3code-bin` from the AUR on Arch Linux, or the official installers from `t3.codes`).

Verify that a non-interactive login shell can find every agent binary you plan to run:

```bash
sh -lc 'command -v claude codex agy grok'
```

If a binary lives under `~/.local/bin` or NVM and does not appear, add that path to `~/.profile` or `~/.t3/service.env`.

### 2. Start the background service

Install and start the persistent user service with T3 Connect enabled and LAN exposure turned off:

```bash
t3 service install
t3 up --connect --no-lan --headless
t3 connect status
```

Approve the device sign-in link printed by `t3 up`, then confirm `t3 connect status` reports an active tunnel.

Two rules keep remote access reliable and safe:

- Keep `--lan` off on shared networks or shared tailnets, because `--lan` opens the server with a pairing code as the only gate on full-access sessions.
- Never run `t3 up --no-connect` once T3 Connect is active, because that command tears down the tunnel and remote clients fail with `tunnel_down` (HTTP 530).

### 3. Add a backup Tailscale route

Configure Tailscale HTTPS on a free port as a fast direct route and fallback when the cloud relay is unreachable:

```bash
sudo tailscale set --operator="$USER"
t3 pair --tailscale --tailscale-serve-port 8444
tailscale serve status
```

T3 Code learns multiple routes to a host automatically and prefers direct LAN or Tailscale routes over the cloud relay when both work.

### 4. Protect memory and set service variables

On Linux, guard the T3 server against the out-of-memory killer when parallel agents consume RAM:

```bash
t3 service protect
t3 service restart
```

Store persistent service environment variables in `~/.t3/service.env` as `KEY=VALUE` lines, then run `t3 service restart` after every edit.

## Desktop app on the same host

Run the desktop app as a client against your background service instead of spawning a second server or a separate `T3CODE_HOME`. A second home directory splits your providers, settings, themes, and listening ports.

1. Close the T3 Code desktop app.
2. Edit `~/.t3/userdata/desktop-settings.json` and set `"localEnvironmentEnabled": false` and `"serverExposureMode": "local-only"`.
3. Start the desktop app normally without setting `T3CODE_HOME`.
4. Pair the app with the running service at `http://127.0.0.1:3773`:

```bash
t3 pair --label desktop --ttl 10m
```

Open the printed `App link` and confirm the backend prompt. Verify with `ss -ltnp | grep t3code` on Linux that only the background service listens on `127.0.0.1:3773`.

## Multi-account Claude and pooled hub wiring

The T3 background service does not load interactive `.zshrc` wrapper functions. Configure each Claude Code account explicitly under **Settings > Providers** in T3 Code. Put variable assignments in **Environment variables**, never in **Launch arguments**.

| Instance ID | Display name | `CLAUDE_CONFIG_DIR` path | Purpose |
|:---|:---|:---|:---|
| `claudeAgent` | Claude (Personal) | Leave empty (`~/.claude/`) | Default personal workspaces |
| `claude-work` | Claude (Work) | `~/.claude-work` | Work repositories |

### Direct multi-account setup

1. Follow [Multi-Account Claude Code Setup](multi-account.md) to log in to `~/.claude-work` and symlink shared `skills`, `hooks`, `agents`, `rules`, and `settings.json` from `~/.claude/`.
2. In T3 Code **Settings > Providers**, edit the default Claude instance (`claudeAgent`) and keep **CLAUDE_CONFIG_DIR path** empty.
3. Add a second Claude instance named `claude-work`, set **Binary path** to `claude`, and set **CLAUDE_CONFIG_DIR path** to `~/.claude-work`.
4. In each work project's settings, disable `claudeAgent`. In each personal project's settings, disable `claude-work`.

### Wiring a pooled hub (`kliproxy-setup`)

If you run the [pooled Claude Code hub](kliproxy-setup.md), set these environment variables on each Claude instance instead of relying on shell wrappers:

| Variable | Value |
|:---|:---|
| `ANTHROPIC_BASE_URL` | Pool URL from `~/.config/cliproxy/<pool>.url` (for example `https://<hub-host>:8317`) |
| `ANTHROPIC_CUSTOM_HEADERS` | `X-Api-Key: <pool access key>` |
| `ENABLE_PROMPT_CACHING_1H` | `1` |
| `CLAUDE_HUB_POOL` | `personal` or `work` |

Never set `ANTHROPIC_AUTH_TOKEN`. That variable overrides your `claude.ai` login and breaks Artifacts and connectors.

### Per-account MCP servers

Claude Code stores user MCP servers in `$HOME/.claude.json` for the default profile. When `CLAUDE_CONFIG_DIR` is set, it stores them in `$CLAUDE_CONFIG_DIR/.claude.json` instead. Register MCP servers explicitly for each secondary account so T3 threads can see them:

```bash
CLAUDE_CONFIG_DIR=~/.claude-work claude mcp add-json --scope user <server-name> '<json>'
```

## Wiring other providers and preventing drift

### Grok Build

Grok Build connects directly in **Settings > Providers > Grok Build** via browser sign-in or an API key override. See [Connecting Grok Build](connecting-grok.md) for subscription setup, API key precedence, and sharing hub skills.

### Antigravity (`agy`)

T3 Code stores provider-scoped Antigravity state under `~/.t3/userdata/providers/antigravity/*/config/`. If you also run standalone `agy`, keep `~/.gemini/config/` and the T3 provider directory pointed at the same symlinked rules, hooks, and skills so behavior stays identical.

### Secondary environments and Codex Computer Use

Some tasks need another operating system, such as Codex Computer Use on a Windows desktop. On that machine, run the T3 desktop app with its local environment and Tailscale HTTPS enabled instead of a headless service. The agent can then reach the active GUI session.

Enable **Settings > Labs > Linked environments** on both machines and link the secondary host under **Settings > Environments > Linked environments**. Threads on your primary host can then dispatch tasks to that environment without switching devices.

## Exposing T3 Code over Remote MCP

T3 Code exposes an HTTP MCP server at `https://<address>/mcp` over T3 Connect or Tailscale HTTPS. External CLI clients and cloud automations use it to inspect or orchestrate threads.

### Pair a client or headless host

- **Command Palette or UI**: Press `Cmd/Ctrl+K` and select `"Use T3 Code in another app (MCP)"`, or open **Settings > Sharing & access**.
- **Headless CLI**: Create a one-time pairing token from your host shell:

```bash
t3 auth pairing create --label <client-name> --ttl 1h
```

Pass `--scope orchestration:read` to issue a read-only token during initial testing.

### Permission tiers

| Tier | Scope | Recommended use |
|:---|:---|:---|
| **Read Only** | List projects, read thread runs, and inspect diffs (`orchestration:read`) | Testing new MCP clients and read-only reporting |
| **Supervised** | Read state and pause for confirmation before mutating threads or workspaces | Interactive external clients before unattended runs |
| **Full Access** | Launch, message, snooze, and settle threads across linked environments | Trusted chief-of-staff bots and automated workflows |

### Connect CLI clients

Register your T3 host inside Claude Code or Codex CLI:

```bash
claude mcp add --transport http t3 https://<address>/mcp
codex mcp add t3 --url https://<address>/mcp
```

See [Setting up a Grok Bot Chief of Staff](grok-bot-setup.md) to wire a cloud Grok Build Automation bot to this MCP endpoint with authenticated thread alerts.

## Hub skills, themes, and stats

Install the `skills-ops`, `skills-ops-codex`, and `skills-ops-agy` components from this hub to use T3-focused workflows across providers:

| Skill | Role in T3 Code |
|:---|:---|
| `t3-thread-naming` | Standardizes role prefixes (`Owner`, `Orch`, `Build`, `Fix`, `Review`), project placement, and settle rules |
| `t3-seed-prompt` | Generates role-specific opening briefs and Circle rule prompts before launching a thread |
| `circle-rule` | Tracks review and fix loops and stops unproductive spokes cleanly |
| `kifune` | Offloads heavy test suites or builds to remote sandboxes linked back to T3 Code |
| `harness-audit` | Audits `~/.t3/` routing, model pins, nested provider drift, and orchestration prompts |
| `prompt-audit` | Checks prompts and shared `AGENTS.md` files for cross-provider contradictions |

TUI statuslines such as `chrysaki-claude` do not render inside T3 Code. Pair T3 Code with [chrysaki-t3](https://github.com/Kiriketsuki/chrysaki-t3) for T3 UI themes and a local stats page you can view in the T3 browser panel.

## Post-setup checks

| Check | Expected outcome |
|:---|:---|
| T3 Connect | `t3 connect status` on the host reports a connected tunnel |
| Account isolation | Opening a thread in a work repo rejects the personal Claude instance |
| Pooled hub (if used) | The hub status endpoint shows the new session on a pooled seat |
| MCP and Artifacts | A test thread lists expected MCP servers and publishes an Artifact |
| Remote MCP (if enabled) | External MCP clients connect to `https://<address>/mcp` at the chosen permission tier |
| Remote access | Desktop and mobile clients reach the host from outside your LAN |

## Known caveats

- `t3 update` restarts the background service and stops any running agent turn. Prefer a notification timer over automatic updates so you choose when to restart.
- T3 Code's built-in Claude usage card queries your machine login rather than a pooled hub seat. Use the hub status endpoint or the `chrysaki-t3` stats page when pooling seats.
- Pooled provider instances fail if the hub is unreachable because they have no automatic direct-login fallback.

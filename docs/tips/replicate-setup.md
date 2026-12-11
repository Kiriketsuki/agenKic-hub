# Replicating This Setup

Adopt `agenKic-hub` in three progressive profiles instead of wiring every layer on day one. Each profile builds cleanly on the one before it.

## Profile 1: Single machine, terminal only

Start here when you want structured specs, durable terminal sessions, and clean prose on one machine.

### Components to install

- **GitHub CLI and tmux**: Authenticate `gh auth login`, then install `config-tmux` so long agent runs survive dropped terminals.
- **One coding harness**: Pick Claude Code, Codex CLI, Antigravity (`agy`), or Grok Build.
- **Core and writing skills**: Select `skills-core` and `skills-writing` in `./setup/setup.sh` (or `.\setup\setup.ps1` on Windows) for the spec loop, `ste-writing`, and `kilint`.
- **Unified project memory**: Keep one short `AGENTS.md` or gitignored `CLAUDE.md` per repository with exact build, test, and lint commands.
- **Optional terminal theme**: Add `config-zsh`, `ext-tmux-theme`, [chrysaki-claude](https://github.com/Kiriketsuki/chrysaki-claude) (`ext-statusline`), or [chrysaki-pi](https://github.com/Kiriketsuki/chrysaki-pi) for Pi.

### Setup steps

1. Clone the hub and run the interactive installer:

```bash
gh repo clone Kiriketsuki/agenKic-hub
cd agenKic-hub
./setup/setup.sh --dry-run
./setup/setup.sh
```

2. For repeatable installs, copy [`setup/answers.example.yml`](https://github.com/Kiriketsuki/agenKic-hub/blob/main/setup/answers.example.yml) outside git history and run `./setup/setup.sh --profile my-answers.yml`.
3. Launch a `tmux` session and verify your first `/brainstorm`, `/feature-spec`, and `kilint` pass.

Read [Install](../setup/install.md), [Walkthrough](../WALKTHROUGH.md), [CLAUDE.md Curation](claude-md-curation.md), and [Prose Linting with kilint](linters.md).

## Profile 2: Multi-harness workstation

Move to Profile 2 when you switch between harnesses on one workstation and want consistent guard rails, shared memory, and cheap routing.

### Components to add

- **Cross-harness ops skills**: Install `skills-ops`, `skills-ops-codex` (`~/.agents/skills/`), and `skills-ops-agy` (`~/.gemini/config/skills/`).
- **Grok Build auto-discovery**: Point `grok` at your existing `~/.claude/skills/`, `AGENTS.md`, and `CLAUDE.md` stack. Audit hooks before mirroring `~/.claude/settings.json` into `~/.grok/hooks/` so checks never fire twice.
- **Ported guard-rail hooks**: Install shell gates from `harnesses/claude-code/hooks/`, Codex adapters from `harnesses/codex/hooks/`, and `agy-hook-adapter.py` from `harnesses/antigravity/hooks/`.
- **Shared memory (`sim`)**: Create a private `KIMemory` git repository, set `KIMEMORY_DIR`, symlink `tools/sim/bin/*`, and wire `SessionStart` hooks across harnesses.
- **Decision models (`kidecide`)**: Initialize `tools/kidecide` (`git submodule update --init tools/kidecide`) to run fast zero-output-token routing, thread triage, and review gates.
- **Councils and pipelines**: Install `skills-council`, `skills-design`, and `workflows` once your core spec loop runs smoothly.

Read [Harnesses](../setup/harnesses.md), [Connecting Grok Build](connecting-grok.md), [Hooks](hooks.md), [Shared memory with sim (KIMemory)](../tools/sim.md), and [Decision Models Kit](kidecide.md).

## Profile 3: Always-on remote control plane and Chief-of-Staff bot

Move to Profile 3 when you run parallel threads across machines, steer work from mobile or Slack, and separate host compute from thin clients.

### Components to add

- **Canonical Linux or macOS T3 host**: Install the `t3` background service with `t3 up --connect --no-lan --headless`, a Tailscale HTTPS fallback route, `t3 service protect`, and `~/.t3/service.env`.
- **Thin desktop and mobile clients**: Turn off local agent environments on laptops, secondary desktops, and phones so threads always execute on the canonical host.
- **T3 themes and stats**: Pair the host with [chrysaki-t3](https://github.com/Kiriketsuki/chrysaki-t3) for T3 UI themes and a browser-panel session stats page.
- **Multi-account or pooled quota (optional)**: Isolate personal and work config dirs via [Multi-Account Claude Code Setup](multi-account.md), or pool Claude and Codex seats via [kliproxy-setup](https://github.com/Kiriketsuki/kliproxy-setup).
- **Remote sandbox offload (optional)**: Use the [kifune skill](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/ops/kifune/SKILL.md) to offload heavy builds or test suites to short-lived `boat.dev` sandboxes linked back to T3 Code.
- **Linked environments for Windows GUI tasks**: Enable **Settings > Labs > Linked environments** when tasks such as Codex Computer Use need an active Windows desktop session.
- **Cloud Chief-of-Staff bot**: Expose T3 Remote MCP (`https://<address>/mcp`), configure a Grok Build Cloud Automation (`<bot-name>`), and wire the `bot-hook.mjs` alert webhook helper.

Read [Setting up T3 Code](t3-code-setup.md), [Pooled Claude Code Hub](kliproxy-setup.md), and [Setting up a Grok Bot Chief of Staff](grok-bot-setup.md).

## What stays public vs private

Keep reusable tooling in your public fork and keep every credential, personal fact, and private endpoint on local disk or in private repositories.

| Artifact | Keep public or private | Where it lives |
| :--- | :--- | :--- |
| Skills, workflows, hook scripts, and `.tmpl` templates | Public | `agenKic-hub` (`skills/`, `workflows/`, `harnesses/`, `setup/`) |
| Example config fragments (`answers.example.yml`, `hooks.example.json`) | Public | `agenKic-hub` (`setup/`, `harnesses/`) |
| `KIMemory` event logs and private account maps | Private git repo | `$KIMEMORY_DIR` (`events*.jsonl`, `config/accounts.json`) |
| Personal setup profile (`my-answers.yml`) | Private local file | Outside tracked git repositories |
| API keys, bearer tokens, and service variables | Private host env | `.env`, `~/.t3/service.env`, `hub.env`, `~/.config/kidecide/*.key` |
| Automation webhook URLs, T3 pairing tokens, and private hostnames | Private | Password manager and local host environment |
| Machine-specific workspace notes (`CLAUDE.md`) | Gitignored per repo | `<repo>/CLAUDE.md` |

## Component decision matrix

Skip any component until its friction shows up.

| Component or repo | Friction it solves | Profile | Reference |
| :--- | :--- | :--- | :--- |
| `skills-core` + `skills-writing` | Ad-hoc prompts and AI-flavored prose | 1 | [Skills](../skills/index.md), [Prose Linting with kilint](linters.md) |
| `config-tmux` + `config-zsh` | Killed sessions on SSH or laptop disconnect | 1 | [Install](../setup/install.md), [Walkthrough](../WALKTHROUGH.md) |
| `chrysaki-claude` | Hidden context budget, model, and usage state in Claude TUI | 1 (extra) | [chrysaki-claude](https://github.com/Kiriketsuki/chrysaki-claude) |
| `chrysaki-pi` | Unstyled Pi harness terminal UI | 1 (extra) | [chrysaki-pi](https://github.com/Kiriketsuki/chrysaki-pi) |
| `skills-ops-codex` / `skills-ops-agy` | Duplicate skill maintenance across Codex and Antigravity | 2 | [Harnesses](../setup/harnesses.md), [Manual symlinks](../setup/symlinks.md) |
| `harnesses/` guard-rail hooks | Repeated rule violations, bad commits, wrong-account pushes | 2 | [Hooks](hooks.md), [Claude Code hooks](../patterns/hooks.md) |
| `tools/sim/` (`KIMemory`) | Repeated debugging across harnesses and sessions | 2 | [Shared memory with sim (KIMemory)](../tools/sim.md) |
| `kidecide` (`tools/kidecide`) | Wasted output tokens on closed-set routing and gates | 2 | [Decision Models Kit](kidecide.md), [kidecide](https://github.com/Kiriketsuki/kidecide), [Model tiering](../patterns/model-tiering.md) |
| `skills-council` + `workflows` | Unreviewed merges and manual multi-step orchestration | 2 | [Workflows](../workflows/index.md), [Walkthrough](../WALKTHROUGH.md) |
| T3 Code host + thin clients | Tab juggling across devices and local OS mismatches | 3 | [Setting up T3 Code](t3-code-setup.md) |
| `chrysaki-t3` | Missing T3 UI theme and session stats inside T3 panels | 3 (extra) | [chrysaki-t3](https://github.com/Kiriketsuki/chrysaki-t3) |
| `kliproxy-setup` (`tools/kliproxy-setup`) | Idle subscription seats across machines or accounts | 3 (optional) | [Pooled Claude Code Hub](kliproxy-setup.md), [kliproxy-setup](https://github.com/Kiriketsuki/kliproxy-setup) |
| `kifune` skill | Heavy test suites or builds exhausting local RAM | 3 (optional) | [kifune skill](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/ops/kifune/SKILL.md) |
| Grok Bot Chief of Staff | Polling threads manually across Slack, web, and mobile | 3 | [Setting up a Grok Bot Chief of Staff](grok-bot-setup.md) |

## Verify your replication

Run these checks after completing your chosen profile:

```bash
python3 skills/writing/kilint/bin/kilint README.md docs/
bash tools/check-internal-text.sh
sim rebuild --check
```

For Profile 3, also run `t3 connect status` on your canonical host and verify remote MCP access from a paired client before enabling **Full Access**.

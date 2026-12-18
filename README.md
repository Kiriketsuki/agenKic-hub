# agenKic-hub

A public multi-harness agentic hub with 50 skills, 11 multi-agent workflow scripts, and six harness setups. It also ships T3 Code and Grok Build guides, shared memory via `kioku`, terminal configs, and a symlink installer.

Docs site: https://kiriketsuki.github.io/agenKic-hub/

[![One hub, in layers](docs/assets/readme/deck-title.png)](https://kiriketsuki.github.io/agenKic-hub/decks/agentic-workflow/)

## Quick start

```bash
gh repo clone Kiriketsuki/agenKic-hub
cd agenKic-hub
./setup/setup.sh          # Linux / macOS / Git Bash
```

```powershell
.\setup\setup.ps1         # Windows PowerShell
```

The installer lets you pick skill groups, workflows, harnesses, terminal configs, and external rice components. On your first run, pick `skills-core` and `config-tmux`. Copy and edit `setup/answers.example.yml`. Pass `--profile` for a non-interactive run, or pass `--dry-run` to preview changes first. Manual per-OS symlink commands live in [docs/setup/symlinks.md](docs/setup/symlinks.md), and staged profiles live in [docs/tips/replicate-setup.md](docs/tips/replicate-setup.md).

## Start here

New to the hub? Follow [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md). It gives a command and one expected outcome per step, in three tiers plus an extras section for the external rice components.

| Tier | Gets you | Link |
|:---|:---|:---|
| Basics | Install, a durable tmux session, and one completed skill run | [docs/WALKTHROUGH.md#basics](docs/WALKTHROUGH.md#basics) |
| Intermediate | Context handoffs, the full spec loop, guard-rail hooks, council and writing skills | [docs/WALKTHROUGH.md#intermediate](docs/WALKTHROUGH.md#intermediate) |
| Advanced | Multi-agent workflow scripts, adversarial council, authoring a new skill | [docs/WALKTHROUGH.md#advanced](docs/WALKTHROUGH.md#advanced) |
| Extras: the real rice | The statusline, tmux theme, and dots repos, installed through the same component path | [docs/WALKTHROUGH.md#extras-the-real-rice](docs/WALKTHROUGH.md#extras-the-real-rice) |

On Linux or macOS, `setup/walkthrough.sh` runs the Basics tier interactively and checks each step for you. On Windows, run `setup.ps1` then follow the written walkthrough.

## Guides and tips

Practical setup notes for wiring multiple harnesses, remote control planes, shared quotas, and prose checks:

| Guide | Covers | Link |
|:---|:---|:---|
| Replicating this setup | Three staged profiles from one terminal to a multi-machine control plane, plus public vs private boundaries | [docs/tips/replicate-setup.md](docs/tips/replicate-setup.md) |
| Setting up T3 Code | Background host service, T3 Connect vs Tailscale routing, Remote MCP, multi-account wiring, and linked environments | [docs/tips/t3-code-setup.md](docs/tips/t3-code-setup.md) |
| Connecting Grok Build | Connecting Grok Build inside T3 Code or standalone (`grok` CLI), OAuth vs API keys, ACP stdio, and sharing hub skills | [docs/tips/connecting-grok.md](docs/tips/connecting-grok.md) |
| Setting up a Grok Bot Chief of Staff | Running a Grok Build Cloud Automation chief-of-staff bot over T3 Remote MCP with authenticated thread alerts | [docs/tips/grok-bot-setup.md](docs/tips/grok-bot-setup.md) |
| Shared memory with `kioku` | Cross-harness kioku (SIM) setup using a private git log, SessionStart hooks, and BM25 search | [docs/tools/kioku.md](docs/tools/kioku.md) |
| Multi-account Claude Code | Running isolated personal and work config directories switched by workspace path | [docs/tips/multi-account.md](docs/tips/multi-account.md) |
| Pooled Claude and Codex hub | Sharing subscription quotas across machines with `kliproxy-setup` | [docs/tips/kliproxy-setup.md](docs/tips/kliproxy-setup.md) |
| Decision models kit | Calibrated yes/no, choice, and rubric calls with `kidecide` | [docs/tips/kidecide.md](docs/tips/kidecide.md) |
| CLAUDE.md curation | Keeping project and cross-harness memory short and free of duplicate rules | [docs/tips/claude-md-curation.md](docs/tips/claude-md-curation.md) |
| Guard-rail hooks | How lifecycle hooks block bad commits, wrong-account pushes, and syntax errors | [docs/tips/hooks.md](docs/tips/hooks.md) |
| Prose linting with kilint | Running the STE linter locally and in PR checks | [docs/tips/linters.md](docs/tips/linters.md) |

### Skill groups and rice components, in short

Skills sit under `skills/` in five groups, each with its own installer manifest. The groups are `core` (the spec-first loop and `kioku`), `council` (debate before merge), and `design` (reference capture, UI craft, WebGL2 rendering, and browser QA). The remaining two are `writing` (prose style, visuals, and icons) and `ops` (guard rails, T3 Code prompts, and repo maintenance). Two cross-harness manifests (`skills-ops-codex` and `skills-ops-agy`) link ops skills into Codex and Antigravity, while Grok Build discovers `~/.claude/skills/` automatically. Three external components delegate to sibling repos: `ext-statusline` (`Kiriketsuki/chrysaki-claude`), `ext-tmux-theme` (`Kiriketsuki/chrysaki`), and `ext-dots` (`Kiriketsuki/dots`).

## The workflow, in layers

The whole setup, from a bare shell up to the agentic stack. Fifteen layers in four bands. Each layer swaps on its own, and nothing is mandatory. No band depends on a specific tool below it.

Prefer slides? The same tour exists as a presentable deck: [docs/decks/agentic-workflow/](docs/decks/agentic-workflow/), served at https://kiriketsuki.github.io/agenKic-hub/decks/agentic-workflow/. Arrow keys navigate. Print to PDF gives one page per slide.

| Band | Covers | Buys you |
|:---|:---|:---|
| Terminal | emulator, font, multiplexer, prompt, CLI tools | Comfort and session survival |
| Git | lazygit, gh, worktrees | Review speed |
| Agent core | harness, memory, context, hooks, skills, workflows | Where the work happens |
| Automation | Actions, issue-branch, release notes, installer | Runs without you at the keyboard |

![The stack, one frame](docs/assets/readme/deck-stack.png)

### Band 1: terminal foundation

| # | Layer | The idea | Swap for |
|:--|:--|:--|:--|
| 01 | Emulator ([Ghostty](https://ghostty.org/)) | Draws text and forwards keys. One plain config file. It is not the shell. | WezTerm, Kitty, Alacritty, iTerm2, Windows Terminal |
| 02 | Nerd Fonts | Icon glyphs patched into a font's private use area. Prompts, lazygit, and eza assume them. If you see boxes, fix the terminal font setting, not the tool. | Skip if you run a plain prompt and plain `ls` |
| 03 | Multiplexer (tmux) | The session lives on the server. The connection drops, the session does not. A long agent run over SSH survives a closed laptop. Cost: one prefix key. | Zellij, screen, native tabs if you never work remote |
| 04 | Prompt + small tools (Starship) | The prompt shows branch, dirty tree, and last exit code, so you never ask. Small tools are a menu, not a mandate: zoxide, eza, bat, fzf, rg, fd. | p10k, or any prompt that shows git state |

### Band 2: git speed

| # | Layer | The idea |
|:--|:--|:--|
| 05 | lazygit + gh | An agent stages files faster than a browser review can follow. lazygit gives hunk-level staging on single keys. `gh` is how the agent talks to GitHub at all: no `gh auth`, no pull requests. |
| 06 | Worktrees | Two agents in one directory clobber each other. A worktree is a second working directory on the same object database. One agent per worktree, one branch per worktree, merge each result on its own. Used by [parallel-fix](skills/council/parallel-fix/). |

### Band 3: the agent core

| # | Layer | The idea |
|:--|:--|:--|
| 07 | Harness and control plane | Six harness directories sit under `harnesses/`. Three ship hooks and adapters today (`claude-code`, `codex`, `antigravity`), while `opencode`, `pi`, and `hermes` hold scaffolds. Grok Build works as a seventh runtime by auto-discovering `~/.claude/skills/`, `AGENTS.md`, and `CLAUDE.md`. [T3 Code](docs/tips/t3-code-setup.md) unifies them across desktop, web, mobile, and [Grok Bot automations](docs/tips/grok-bot-setup.md). |
| 08 | Project and shared memory | Keep one canonical `AGENTS.md` or `CLAUDE.md` and import it from sibling harnesses (`GEMINI.md`) instead of maintaining duplicate copies. Keep repo instructions short with commands and hard rules. Pair project memory with [kioku](skills/core/kioku/) and the [kioku guide](docs/tools/kioku.md) to share problem hypotheses, attempts, and facts across harnesses. |
| 09 | Context budget | Quality degrades before the window is full. Work freely below about 50 percent of the window, watch it from 50 to 80 percent, and hand off at 80 percent. `/compact <instructions>` lets you steer what the summarizer keeps. `/rewind` then summarize from a chosen message trims a detour. `/btw` asks a side question that stays out of the history. With [context-handoff](skills/core/context-handoff/) → [context-resume](skills/core/context-resume/), you decide what survives. |
| 10 | Hooks | A prompt asks the model to behave. A hook is a shell command the harness runs regardless. Exit 0 proceeds, exit 2 blocks and hands stderr back. If you stated a rule twice and the model still forgot it, that rule becomes a hook. |
| 11 | Skills | 50 directories across five groups, each with a `SKILL.md` that states when to trigger. Independent: take brainstorm and leave the councils, or the reverse. Full tables sit under [Skills](#skills) below. |
| 12 | Adversarial council | Real spawned agents, not prose sections in one reply. One model writing both sides agrees with itself. Advocates argue cited, critics never soften without a reason, a questioner fires "why?" at uncited claims, an arbiter returns FOR, AGAINST, or CONDITIONAL. Concessions are permanent. |
| 13 | spec-loop + model tiering | A spec decomposes into a dependency DAG. Unblocked leaves build in parallel worktree waves. Every PR faces a council and merges on unconditional FOR. The script only coordinates, only agents touch the world. Tiering: top model for design and hard root-causing, mid tier for the fan-out. One 33-agent run that inherited the top model everywhere burned 2M tokens. Escalate only after the mid tier failed. |
| 14 | Prose as a build artifact | Agents write commits, PR bodies, and docs at volume, and left alone they drift into filler. [ste-writing](skills/writing/ste-writing/) sets the house style, [kilint](skills/writing/kilint/) measures it in a PostToolUse hook and in CI. Under 1.5 violations per 100 words is clean. Do not chase zero, and form linting cannot fix a wrong claim. |

### Band 4: automation

| # | Layer | The idea |
|:--|:--|:--|
| 15 | CI | Seven workflows: CI checks, CI hub tests (`kilint`, workflows, skill frontmatter, hooks, setup, `kioku`), docs deploy, release, STE lint gate, stream-launcher tests, and an issue-branch handler. Credentials live in repo secrets, never in the YAML. |
| n/a | Installer | The installer enforces the modularity. One manifest per component, bash and PowerShell scripts, `{{variable}}` templates for machine values, `--dry-run` to preview. Existing files move to `.bak`. Re-running only replaces links it made itself. |

### Adoption order

Do not install fifteen layers tonight. Add a layer when its friction shows up:

| Friction you feel | Layer that fixes it |
|:---|:---|
| A dropped link killed a long run | tmux |
| You repeat project context every session | CLAUDE.md or AGENTS.md |
| Reviewing a diff in a browser is slow | lazygit |
| It forgot a rule you stated twice | hooks |
| Context ran out mid-task | context-handoff |
| Two agents overwrote each other | worktrees |
| A plausible plan broke something | council |
| Commit messages read like filler | ste-writing + kilint |
| Juggling terminal tabs across providers and devices | T3 Code ([setup guide](docs/tips/t3-code-setup.md)) |
| Adding xAI capacity to the same skill and rules stack | Grok Build ([connection guide](docs/tips/connecting-grok.md)) |
| Fixes repeat across Claude, Codex, and Antigravity | kioku |

![Add a layer when the friction shows up](docs/assets/readme/deck-adoption.png)

Feel none of these? Install nothing.

## What is here

| Directory | Contents |
|:---|:---|
| [`skills/`](skills/) | 50 skills in 5 groups (`core`, `council`, `design`, `ops`, `writing`), symlinked into `~/.claude/skills/`, `~/.agents/skills/`, and `~/.gemini/config/skills/`, and auto-discovered by Grok Build |
| [`workflows/`](workflows/) | 11 multi-agent Workflow scripts plus 2 smoke test harnesses |
| [`harnesses/`](harnesses/) | 6 runtime directories: landed hooks/adapters for Claude Code, Codex, and Antigravity (`agy`), plus scaffolds for OpenCode, Pi, and Hermes |
| [`tools/`](tools/) | [`kioku`](docs/tools/kioku.md) (SIM CLI and hook), `kliproxy-setup` (submodule), `kidecide` (submodule), `stream-launcher` (WIP), and `check-internal-text.sh` |
| [`config/`](config/) | Terminal environment: tmux, zsh fragments, statusline pointer |
| [`setup/`](setup/) | Cross-platform installer with component picker, templates, and relative-link logic |
| [`docs/`](docs/) | Source for the mkdocs-material documentation site |

## Skills

![The skills in the hub](docs/assets/readme/deck-skills.png)

Install skill groups with `./setup/setup.sh` or `.\setup\setup.ps1`. Use `skills-ops-codex` (`~/.agents/skills/`) for Codex CLI and `skills-ops-agy` (`~/.gemini/config/skills/`) for Antigravity. Grok Build discovers `~/.claude/skills/` automatically or reads symlinks placed under `~/.grok/skills/`.

### Core (17)

| Skill | What it does |
|:---|:---|
| [agent-route](skills/core/agent-route/) | Recommend the right subagent type for a task |
| [brainstorm](skills/core/brainstorm/) | Collaborative design exploration before implementation, one question at a time |
| [brainstorm-grill](skills/core/brainstorm-grill/) | The relentless variant: interrogates a plan along the decision-tree frontier |
| [context-handoff](skills/core/context-handoff/) | Write a session handoff before context runs out |
| [context-resume](skills/core/context-resume/) | Resume work from a previous session handoff |
| [critique-loop](skills/core/critique-loop/) | Build a rubric, run independent critique rounds, or do both |
| [decision-models](skills/core/decision-models/) | Route, classify, score, and gate with calibrated decision models (Gemini Decision 1, TypeSafe Jev, and kidecide) |
| [feature-spec](skills/core/feature-spec/) | Interview-driven feature spec with Gherkin acceptance scenarios |
| [goal-writer](skills/core/goal-writer/) | Draft verifiable goals, grill them with your team on a session page, then finalize |
| [grill-me](skills/core/grill-me/) | Grills a plan until every decision is settled, then writes a brief.md decision record and stops |
| [implement-spec](skills/core/implement-spec/) | Implement a written spec task by task |
| [merge-next](skills/core/merge-next/) | Merge the current branch and advance to the next sibling |
| [reframe](skills/core/reframe/) | Teaches the expert terms for an idea, borrows terms from neighbouring fields, then rewrites the description (from pstack) |
| [reframepen](skills/core/reframepen/) | Reframes a problem, commits the coordinator to one direction, and sharpens `--task` and `--done` for child threads |
| [rubric-builder](skills/core/rubric-builder/) | Define concrete scoring anchors, weights, and required evidence |
| [sharpen](skills/core/sharpen/) | Makes a task deeper, not bigger, then rewrites the prompt (from pstack) |
| [kioku](skills/core/kioku/) | Shared kioku (SIM) store for problem hypotheses, attempts, and durable facts across harnesses |

### Council (4)

| Skill | What it does |
|:---|:---|
| [adversarial-council](skills/council/adversarial-council/) | Adversarial debate over a decision or plan: advocates, critics, questioner, arbiter |
| [council-fix](skills/council/council-fix/) | One-command council review pipeline that ends in a prioritized fix plan |
| [council-supervisor](skills/council/council-supervisor/) | Supervised multi-round council with heartbeats, checkpoints, and agent replacement |
| [parallel-fix](skills/council/parallel-fix/) | Fan out independent fixes to parallel worktree agents |

### Design (5)

| Skill | What it does |
|:---|:---|
| [kimpeccable](skills/design/kimpeccable/) | Frontend design suite rebased on pbakaus/impeccable with anti-slop bans, optical and interaction craft, normalize, and dense ops HUD rules |
| [taste-extract](skills/design/taste-extract/) | Extracts a visual reference into a live HTML specimen canvas with `:root` tokens, numeric rules, and an optional `DESIGN.md` freeze |
| [threejs-webgl2-rendering](skills/design/threejs-webgl2-rendering/) | Realistic Three.js and WebGL2 browser rendering using baked lighting, ambient-cube probes, octahedral reflections, TAA, quality presets, and `?qa` checks |
| [ui-polish-loop](skills/design/ui-polish-loop/) | Runs a 5-step browser QA loop (worst-case data, layout shift, mobile native, motion review, and screenshot-every-state gate) |
| [ui-research](skills/design/ui-research/) | Researches live UI products, open-source components, and ARIA specs before design, then delivers one concrete build direction or handoff |

### Ops (15)

| Skill | What it does |
|:---|:---|
| [artifact-prune](skills/ops/artifact-prune/) | Triage stale and duplicate claude.ai artifacts, then delete or merge them with a saved copy |
| [circle-rule](skills/ops/circle-rule/) | Tracks review and fix rounds, when to stop an approach, and parent follow-up |
| [croc-send](skills/ops/croc-send/) | Send files between machines with croc over tailscale |
| [garden-repo](skills/ops/garden-repo/) | Run one bounded gardening pass to replace recurring repo weeds with mechanical rules |
| [harness-audit](skills/ops/harness-audit/) | Audits agent harness code, hooks, compaction, and settings across T3 Code, Antigravity, Codex, and Claude Code |
| [insights-to-vault](skills/ops/insights-to-vault/) | Archive a Claude Code Insights report into an Obsidian vault |
| [kifune](skills/ops/kifune/) | Offloads a heavy test or build job to a throwaway boat.dev sandbox linked to T3 Code |
| [mcp-improver](skills/ops/mcp-improver/) | Audits, shrinks, and hardens MCP server tool surfaces for token budget, annotations, strict schemas, scoping, and response caps |
| [orchestration-tracker](skills/ops/orchestration-tracker/) | Build and run one Artifact page per long goal: dependency graph, status, timeline, checklist |
| [prompt-audit](skills/ops/prompt-audit/) | Audits prompts, rules, skills, tool descriptions, and request code across harnesses and models |
| [release-notes-enricher](skills/ops/release-notes-enricher/) | Enrich git-cliff release notes with prose summaries |
| [repo-hooks](skills/ops/repo-hooks/) | Install and manage the repo's git hook conventions |
| [security-scan](skills/ops/security-scan/) | Audit Claude Code configuration for security risks with AgentShield |
| [t3-seed-prompt](skills/ops/t3-seed-prompt/) | Builds the seed prompt for a new T3 thread from its role, with an opt-in add-on |
| [t3-thread-naming](skills/ops/t3-thread-naming/) | Names and organizes T3 Code threads with role prefixes, hierarchy, placement, and lifecycle rules |

### Writing (9)

| Skill | What it does |
|:---|:---|
| [animated-artifacts](skills/writing/animated-artifacts/) | Builds an animated scenario player artifact: tabs of cases, shared clock, moving actors, zone holders, event log, and verdict per stage |
| [animation-video](skills/writing/animation-video/) | Renders an HTML or SVG animation to mp4 frame by frame via Playwright and ffmpeg, with no screen recording |
| [cover-letter](skills/writing/cover-letter/) | Cover letter from a job posting, rendered as a LaTeX-quality PDF |
| [kiconmaker](skills/writing/kiconmaker/) | Designs a consistent custom SVG icon set, renders each icon and its hover motion to check it by eye, and wires the set into the UI |
| [kilint](skills/writing/kilint/) | Prose linter for the STE house style |
| [kisometric](skills/writing/kisometric/) | Builds isometric technical SVG drawings from world coordinates with portable OKLab themes, contact sheets, and automated lint checks |
| [natural-voice](skills/writing/natural-voice/) | Give guides, decks and lesson material a natural, human voice |
| [ste-writing](skills/writing/ste-writing/) | Rewrite AI-flavored prose into a controlled house style |
| [visual-explainer](skills/writing/visual-explainer/) | Self-contained HTML pages that explain systems, diffs, and plans visually |

## Critique and revision

Install the `skills-core` group to get both skills. Invoke `critique-loop` and choose an action:

- **Build rubric** creates scoring criteria and stops.
- **Run critique loop** improves work against an existing rubric.
- **Build rubric and run** does both.

For example, ask: "Use critique-loop with two reviewers, five rounds, and a score above 8 in every dimension."
In Codex, tag `$critique-loop`. You can also invoke `rubric-builder` directly.

Configure thresholds, weights, review counts, round limits, time limits, and early stopping.
The loop preserves review evidence and reports when the limit ends without a passing result.
Read the [configuration contract](skills/core/critique-loop/references/contracts.md) for defaults and file formats.

## Workflows

Scripts for the Claude Code Workflow tool: council loops, spec loops, ultracode fix and implement pipelines, and worked examples for data pipelines. Each file carries a header comment stating what to customize. Read [authoring workflows](docs/patterns/authoring-workflows.md) and the [workflows catalog](docs/workflows/index.md).

## Experimental tools

The [stream launcher](tools/stream-launcher/README.md) opens existing branches in worktrees. It also starts agents in tmux windows. **It is a work in progress**, not a production supervisor or security sandbox. The installer does not install it.

Read its tuning guide before use. It covers agent arguments, setup profiles, worktree naming, tmux placement, sharing limits, and troubleshooting. Copy the fictional examples outside the hub and start with `--dry-run`.

## Patterns

Articles distilled from daily agentic use: the debugging protocol, workflow model tiering, council patterns, and clip-path borders. A Gherkin primer covers how to read the specs these skills produce. Start at [docs/patterns/index.md](docs/patterns/index.md).

## Companion repos

| Repo | Role |
|:---|:---|
| [chrysaki-claude](https://github.com/Kiriketsuki/chrysaki-claude) | Four-line Claude Code terminal statusline on chrysaki-core tokens |
| [chrysaki-t3](https://github.com/Kiriketsuki/chrysaki-t3) | T3 Code UI themes and a browser-panel session stats page |
| [chrysaki-pi](https://github.com/Kiriketsuki/chrysaki-pi) | Theme port for the Pi harness |
| [kliproxy-setup](https://github.com/Kiriketsuki/kliproxy-setup) | Pooled Claude and Codex proxy hub over Tailscale (`tools/kliproxy-setup` submodule) |
| [kidecide](https://github.com/Kiriketsuki/kidecide) | Calibrated decision model CLI and library (`tools/kidecide` submodule) |

## License and attribution

Several skills adapt upstream work and state the credits in frontmatter and attribution files. Core and writing ports come from anthropics/claude-plugins-official (brainstorm), mattpocock grilling (brainstorm-grill), and nicobailon/visual-explainer (visual-explainer). Design skills adapt pbakaus/impeccable (Apache-2.0), jakubkrehel/make-interfaces-feel-better (MIT), vercel-labs/web-interface-guidelines (MIT), ibelick/skills (MIT), and emilkowalski/skills (MIT). Keep those notices when redistributing.

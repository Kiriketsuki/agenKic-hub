# agenKic-hub

A public agentic hub: Claude Code skills, multi-agent workflows, harness setups, and
terminal configs, with an installer that adapts them to your machine.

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

The setup script asks which components you want (skill groups, workflows, harness
configs, tmux, zsh, statusline, external rice components). It asks for your template
variables, then symlinks everything into place. Pass
`--profile setup/answers.example.yml` (copy and edit it first) for a non-interactive
run. Manual per-OS symlink commands live in
[docs/setup/symlinks.md](docs/setup/symlinks.md).

## Start here

New to the hub? Follow [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md). It gives a command
and one expected outcome per step, in three tiers plus an extras section for the
external rice components.

| Tier | Gets you | Link |
|:---|:---|:---|
| Basics | Install, a durable tmux session, and one completed skill run | [docs/WALKTHROUGH.md#basics](docs/WALKTHROUGH.md#basics) |
| Intermediate | Context handoffs, the full spec loop, guard-rail hooks, council and writing skills | [docs/WALKTHROUGH.md#intermediate](docs/WALKTHROUGH.md#intermediate) |
| Advanced | Multi-agent workflow scripts, adversarial council, authoring a new skill | [docs/WALKTHROUGH.md#advanced](docs/WALKTHROUGH.md#advanced) |
| Extras: the real rice | The statusline, tmux theme, and dots repos, installed through the same component path | [docs/WALKTHROUGH.md#extras-the-real-rice](docs/WALKTHROUGH.md#extras-the-real-rice) |

On Linux or macOS, `setup/walkthrough.sh` runs the Basics tier interactively and
checks each step for you. On Windows, run `setup.ps1` then follow the written
walkthrough.

### Skill groups and rice components, in short

Skills sit under `skills/` in five groups, each with its own installer manifest.
The groups are `core` (the spec-first loop), `council` (debate before merge), and
`design` (reference capture, UI craft, and browser QA). The remaining two are
`writing` (the prose house style and its linter) and `ops` (guard rails and repo
maintenance). Three further components delegate to sibling repos instead of
absorbing their content: `ext-statusline` (Kiriketsuki/chrysaki-claude),
`ext-tmux-theme` (Kiriketsuki/chrysaki), and `ext-dots` (Kiriketsuki/dots). The full
skills table sits under [Skills](#skills) below. The walkthrough's
[skill groups](docs/WALKTHROUGH.md#the-skill-groups) section spells out
what each group buys you.

## The workflow, in layers

The whole setup, from a bare shell up to the agentic stack. Fifteen layers in
four bands. Each layer swaps on its own, and nothing is mandatory. No band
depends on a specific tool below it.

Prefer slides? The same tour exists as a presentable deck:
[docs/decks/agentic-workflow/](docs/decks/agentic-workflow/), served at
https://kiriketsuki.github.io/agenKic-hub/decks/agentic-workflow/. Arrow keys
navigate. Print to PDF gives one page per slide.

| Band | Covers | Buys you |
|:---|:---|:---|
| Terminal | emulator, font, multiplexer, prompt, CLI tools | Comfort and session survival |
| Git | lazygit, gh, worktrees | Review speed |
| Agent core | harness, memory, context, hooks, skills, workflows | Where the work happens |
| Automation | Actions, issue-branch, release notes, installer | Runs without you at the keyboard |

![The stack, one frame](docs/assets/readme/deck-stack.png)

### Band 1: terminal foundation

| # | Layer | The idea | Swap for |
|:--|:---|:---|:---|
| 01 | Emulator ([Ghostty](https://ghostty.org/)) | Draws text and forwards keys. One plain config file. It is not the shell. | WezTerm, Kitty, Alacritty, iTerm2, Windows Terminal |
| 02 | Nerd Fonts | Icon glyphs patched into a font's private use area. Prompts, lazygit, and eza assume them. If you see boxes, fix the terminal font setting, not the tool. | Skip if you run a plain prompt and plain `ls` |
| 03 | Multiplexer (tmux) | The session lives on the server. The connection drops, the session does not. A long agent run over SSH survives a closed laptop. Cost: one prefix key. | Zellij, screen, native tabs if you never work remote |
| 04 | Prompt + small tools (Starship) | The prompt shows branch, dirty tree, and last exit code, so you never ask. Small tools are a menu, not a mandate: zoxide, eza, bat, fzf, rg, fd. | p10k, or any prompt that shows git state |

### Band 2: git speed

| # | Layer | The idea |
|:--|:---|:---|
| 05 | lazygit + gh | An agent stages files faster than a browser review can follow. lazygit gives hunk-level staging on single keys. `gh` is how the agent talks to GitHub at all: no `gh auth`, no pull requests. |
| 06 | Worktrees | Two agents in one directory clobber each other. A worktree is a second working directory on the same object database. One agent per worktree, one branch per worktree, merge each result on its own. Used by [parallel-fix](skills/council/parallel-fix/). |

### Band 3: the agent core

| # | Layer | The idea |
|:--|:---|:---|
| 07 | Harness | The runtime that holds the agent. This repo scaffolds five: Claude Code (primary, `~/.claude/`), Codex CLI (`~/.codex/`), OpenCode (`~/.config/opencode/`), Pi and Hermes (README-only scaffolds). Skills install separately. The harness only wires them. |
| 08 | Project memory | `CLAUDE.md` loads every session. `AGENTS.md` is the cross-tool file. Import one from the other, never keep two copies. A few dozen lines: commands and hard rules. A long memory file competes with the task for attention. |
| 09 | Context budget | Quality degrades before the window is full. Work freely below about 50 percent of the window, watch it from 50 to 80 percent, and hand off at 80 percent. `/compact <instructions>` lets you steer what the summarizer keeps. `/rewind` then summarize from a chosen message trims a detour. `/btw` asks a side question that stays out of the history. With [context-handoff](skills/core/context-handoff/) → [context-resume](skills/core/context-resume/), you decide what survives. |
| 10 | Hooks | A prompt asks the model to behave. A hook is a shell command the harness runs regardless. Exit 0 proceeds, exit 2 blocks and hands stderr back. If you stated a rule twice and the model still forgot it, that rule becomes a hook. |
| 11 | Skills | 43 directories, each with a `SKILL.md` that says when to trigger. Independent: take brainstorm and leave the councils, or the reverse. Full table below. |
| 12 | Adversarial council | Real spawned agents, not prose sections in one reply. One model writing both sides agrees with itself. Advocates argue cited, critics never soften without a reason, a questioner fires "why?" at uncited claims, an arbiter returns FOR, AGAINST, or CONDITIONAL. Concessions are permanent. |
| 13 | spec-loop + model tiering | A spec decomposes into a dependency DAG. Unblocked leaves build in parallel worktree waves. Every PR faces a council and merges on unconditional FOR. The script only coordinates, only agents touch the world. Tiering: top model for design and hard root-causing, mid tier for the fan-out. One 33-agent run that inherited the top model everywhere burned 2M tokens. Escalate only after the mid tier failed. |
| 14 | Prose as a build artifact | Agents write commits, PR bodies, and docs at volume, and left alone they drift into filler. [ste-writing](skills/writing/ste-writing/) sets the house style, [kilint](skills/writing/kilint/) measures it in a PostToolUse hook and in CI. Under 1.5 violations per 100 words is clean. Do not chase zero, and form linting cannot fix a wrong claim. |

### Band 4: automation

| # | Layer | The idea |
|:--|:---|:---|
| 15 | CI | Nine workflows: docs, release, three version workflows, an STE lint gate, a CI job for the tests, a stream-launcher check, and an issue-branch handler that turns an issue into a branch on its own. Credentials live in repo secrets, never in the YAML. |
| n/a | Installer | The installer enforces the modularity. One manifest per component, bash and PowerShell scripts, `{{variable}}` templates for machine values, `--dry-run` to preview. Existing files move to `.bak`. Re-running only replaces links it made itself. |

### Adoption order

Do not install fifteen layers tonight. Add a layer when its friction shows up:

| Friction you feel | Layer that fixes it |
|:---|:---|
| A dropped link killed a long run | tmux |
| You repeat project context every session | CLAUDE.md |
| Reviewing a diff in a browser is slow | lazygit |
| It forgot a rule you stated twice | hooks |
| Context ran out mid-task | context-handoff |
| Two agents overwrote each other | worktrees |
| A plausible plan broke something | council |
| Commit messages read like filler | ste-writing + kilint |

![Add a layer when the friction shows up](docs/assets/readme/deck-adoption.png)

Feel none of these? Install nothing.

## What is here

| Directory | Contents |
|:---|:---|
| [`skills/`](skills/) | 43 Claude Code skills, install into `~/.claude/skills/` |
| [`workflows/`](workflows/) | Multi-agent Workflow scripts for the Claude Code Workflow tool |
| [`tools/stream-launcher/`](tools/stream-launcher/) | WIP standalone launcher with examples and a tuning guide. Manual use only |
| [`harnesses/`](harnesses/) | Per-harness setup: Claude Code, Codex, OpenCode, Pi, Hermes |
| [`config/`](config/) | Terminal environment: tmux, zsh fragments, statusline |
| [`setup/`](setup/) | Cross-platform installer with component picker and templating |
| [`docs/`](docs/) | Source for the docs site (mkdocs-material) |

## Skills

![The skills in the hub](docs/assets/readme/deck-skills.png)

| Skill | What it does |
|:---|:---|
| [adversarial-council](skills/council/adversarial-council/) | Adversarial debate over a decision or plan: advocates, critics, questioner, arbiter |
| [agent-route](skills/core/agent-route/) | Recommend the right subagent type for a task |
| [animated-artifacts](skills/writing/animated-artifacts/) | Builds an animated scenario player artifact: tabs of cases, shared clock, moving actors, zone holders, event log, and verdict per stage |
| [animation-video](skills/writing/animation-video/) | Renders an HTML or SVG animation to mp4 frame by frame via Playwright and ffmpeg, with no screen recording |
| [artifact-prune](skills/ops/artifact-prune/) | Triage stale and duplicate claude.ai artifacts, then delete or merge them with a saved copy |
| [brainstorm](skills/core/brainstorm/) | Collaborative design exploration before implementation, one question at a time |
| [brainstorm-grill](skills/core/brainstorm-grill/) | The relentless variant: interrogates a plan along the decision-tree frontier |
| [circle-rule](skills/ops/circle-rule/) | Tracks review and fix rounds, when to stop an approach, and parent follow-up |
| [grill-me](skills/core/grill-me/) | Grills a plan until every decision is settled, then writes a brief.md decision record and stops |
| [reframe](skills/core/reframe/) | Teaches the expert terms for an idea, borrows terms from neighbouring fields, then rewrites the description (from pstack) |
| [sharpen](skills/core/sharpen/) | Makes a task deeper, not bigger, then rewrites the prompt (from pstack) |
| [context-handoff](skills/core/context-handoff/) | Write a session handoff before context runs out |
| [context-resume](skills/core/context-resume/) | Resume work from a previous session handoff |
| [council-fix](skills/council/council-fix/) | One-command council review pipeline that ends in a prioritized fix plan |
| [council-supervisor](skills/council/council-supervisor/) | Supervised multi-round council with heartbeats, checkpoints, and agent replacement |
| [cover-letter](skills/writing/cover-letter/) | Cover letter from a job posting, rendered as a LaTeX-quality PDF |
| [critique-loop](skills/core/critique-loop/) | Build a rubric, run independent critique rounds, or do both |
| [croc-send](skills/ops/croc-send/) | Send files between machines with croc over tailscale |
| [decision-models](skills/core/decision-models/) | Route, classify, score, and gate with calibrated decision models (Gemini Decision 1, TypeSafe Jev, and kidecide) |
| [feature-spec](skills/core/feature-spec/) | Interview-driven feature spec with Gherkin acceptance scenarios |
| [goal-writer](skills/core/goal-writer/) | Draft verifiable goals, grill them with your team on a session page, then finalize |
| [harness-audit](skills/ops/harness-audit/) | Audits agent harness code, hooks, compaction, and settings across T3 Code, Antigravity, Codex, and Claude Code |
| [implement-spec](skills/core/implement-spec/) | Implement a written spec task by task |
| [insights-to-vault](skills/ops/insights-to-vault/) | Archive a Claude Code Insights report into a notes vault |
| [kifune](skills/ops/kifune/) | Offloads a heavy test or build job to a throwaway boat.dev sandbox linked to T3 Code |
| [kimpeccable](skills/design/kimpeccable/) | Frontend design suite rebased on pbakaus/impeccable v4.13.2 with anti-slop bans, optical and interaction craft, normalize, and dense ops HUD rules |
| [kiconmaker](skills/writing/kiconmaker/) | Designs a consistent custom SVG icon set, renders each icon and its hover motion to check it by eye, and wires the set into the UI |
| [kilint](skills/writing/kilint/) | Prose linter for the STE house style |
| [merge-next](skills/core/merge-next/) | Merge the current branch and advance to the next sibling |
| [orchestration-tracker](skills/ops/orchestration-tracker/) | Build and run one Artifact page per long goal: dependency graph, status, timeline, checklist |
| [parallel-fix](skills/council/parallel-fix/) | Fan out independent fixes to parallel worktree agents |
| [prompt-audit](skills/ops/prompt-audit/) | Audits prompts, rules, skills, tool descriptions, and request code across harnesses and models |
| [release-notes-enricher](skills/ops/release-notes-enricher/) | Enrich git-cliff release notes with PR prose summaries |
| [repo-hooks](skills/ops/repo-hooks/) | Install and manage the repo's git hook conventions |
| [rubric-builder](skills/core/rubric-builder/) | Define concrete scoring anchors, weights, and required evidence |
| [security-scan](skills/ops/security-scan/) | Audit Claude Code configuration for security risks with AgentShield |
| [ste-writing](skills/writing/ste-writing/) | Rewrite AI-flavored prose into a controlled house style |
| [natural-voice](skills/writing/natural-voice/) | Give guides, decks and lesson material a natural, human voice |
| [t3-seed-prompt](skills/ops/t3-seed-prompt/) | Builds the seed prompt for a new T3 thread from its role, with an opt-in AutoConnect add-on |
| [t3-thread-naming](skills/ops/t3-thread-naming/) | Names and organizes T3 Code threads with role prefixes, hierarchy, placement, and lifecycle rules |
| [taste-extract](skills/design/taste-extract/) | Extracts a visual reference into a live HTML specimen canvas with :root tokens, numeric rules, and an optional DESIGN.md freeze |
| [ui-polish-loop](skills/design/ui-polish-loop/) | Runs a 5-step browser QA loop (worst-case data, layout shift, mobile native, motion review, and screenshot-every-state gate) |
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

Scripts for the Claude Code Workflow tool: council loops, spec loops, ultracode
fix and implement pipelines, and worked examples for data pipelines. Each file
carries a header comment stating what to customize. Catalog:
[docs/workflows/index.md](docs/workflows/index.md).

## Experimental tools

The [stream launcher](tools/stream-launcher/README.md) opens existing branches in worktrees.
It also starts agents in tmux windows. **It is a work in progress**, not a
production supervisor or security sandbox. The installer does not install it.

Read its tuning guide before use. It covers agent arguments, setup profiles,
worktree naming, tmux placement, sharing limits, and troubleshooting. Copy the
fictional examples outside the hub and start with `--dry-run`.

## Patterns

Articles distilled from daily agentic use: the debugging protocol, workflow
model tiering, council patterns, and clip-path borders. A Gherkin primer
covers how to read the specs these skills produce. Start at
[docs/patterns/index.md](docs/patterns/index.md).

## License and attribution

Several skills adapt upstream work and state the credits in frontmatter and attribution files.
Core and writing ports come from anthropics/claude-plugins-official (brainstorm),
mattpocock grilling (brainstorm-grill), and nicobailon/visual-explainer (visual-explainer).
Design skills adapt pbakaus/impeccable (Apache-2.0), jakubkrehel/make-interfaces-feel-better (MIT),
vercel-labs/web-interface-guidelines (MIT), ibelick/skills (MIT), and emilkowalski/skills (MIT).
Keep those notices when redistributing.

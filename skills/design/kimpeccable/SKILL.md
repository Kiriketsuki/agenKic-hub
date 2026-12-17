---
name: kimpeccable
description: "Use to design, redesign, critique, audit, polish, normalize, or animate a frontend: websites, landing pages, ops dashboards, HUDs, app UI, components, native iOS or Android screens, or a DESIGN.md system. Supports /kimpeccable <command> for all 24 upstream commands plus normalize."
version: 4.13.2-kimpeccable.1
user-invocable: true
argument-hint: "[shape | audit | critique | animate | bolder | colorize | delight | layout | overdrive | quieter | typeset | adapt | clarify | distill | harden | onboard | optimize | polish | normalize | init | document | extract | live | generate] [target]"
license: "Apache-2.0 (adapted from pbakaus/impeccable v4.13.2; includes MIT rules from jakubkrehel/make-interfaces-feel-better and vercel-labs/web-interface-guidelines)"
---

Use this skill to ship production frontend interfaces with clear direction, strict craft discipline, and zero AI slop. It upgrades the `kimpeccable` fork onto upstream `pbakaus/impeccable` v4.13.2. It also folds in our anti-slop ban list, surface and interaction craft rules, and dense ops dashboard and HUD guidance.

Core principles:

- Finish the job with complete code, except assets that the user must supply.
- Match ambition to the surface mode. Persuade and Experience surfaces use bold visual commitment. Operate and Read surfaces prioritize precision, scanability, and familiar patterns.
- Inspect rendered output at real shipped widths (`<skill-base-dir>/scripts/impeccable shot <page>`). Fix what one batched inspection shows before you run a second check.
- Start from real component primitives in the project stack and re-skin them with `DESIGN.md` tokens instead of building generic widgets from scratch.

## Companion design skills

Use sibling skills in `skills/design/` for adjacent phases instead of duplicating their work here:

- Use `ui-research` before designing to study live products, open-source components, and accessibility specs, then settle one interaction direction.
- Use `taste-extract` before building when you have a visual reference (URL, screenshot, video, or app) to capture as a live token canvas and `DESIGN.md`.
- Use `ui-polish-loop` after building to run the 5-step browser stress test (worst-case data, layout shift, mobile native, animation review, and screenshot-every-state gate).
- Use `kiconmaker` when the project needs a consistent custom SVG icon set.

## Setup

1. Run `<skill-base-dir>/scripts/impeccable context` once per session from the user project root. Resolve `<skill-base-dir>` to the directory that holds this `SKILL.md`, falling back to `.claude/skills/kimpeccable` when the runtime omits it. On Windows shells without `sh`, run `<skill-base-dir>/scripts/impeccable.cmd` instead. Pass `--target <path>` for a named file or route. The launcher runs the pinned self-contained engine binary (`scripts/VERSION`, verified against `scripts/engine-checksums.txt`) and loads `PRODUCT.md`, `DESIGN.md`, and surface briefs.
2. Load the playbook for the request. Use the Commands table below for an explicit or implied command, or load [reference/new-work.md](reference/new-work.md) for a new surface or replacement visual world. Load [reference/new-work-world.md](reference/new-work-world.md) when you create or replace a visual world, [reference/new-work-comp.md](reference/new-work-comp.md) for comp-led builds, and [reference/critique-rubric.md](reference/critique-rubric.md) when a critique runs inline. Inspect the target and incumbent visual truth before you edit files.
3. After analysis and direction settle, read [reference/craft-floor.md](reference/craft-floor.md) before any UI edit, including small refinements. It holds the quality floor, the anti-slop ban list, optical and interaction craft rules, and dense ops checks. Skip it for planning-only work.

If the launcher fails or returns an error on the first call, do not retry it. Tell the user that context loading did not run and that you will read `PRODUCT.md` and `DESIGN.md` directly. Then continue steps 2 and 3 with available tools.

## Design rules

- The user brief wins. Honor pinned aesthetics, fonts, materials, and palettes even when a default rule flags them.
- Refinement preserves the incumbent visual world, copy, and out-of-scope code. Ask before you change factual copy or add claims. Redesign keeps product truth and function, then replaces the old look and `DESIGN.md` cleanly.
- Keep symbols tied to militarism, supremacy, or hate movements out of decorative motifs and badges. Keep factual documentation unchanged.
- Treat missing `DESIGN.md` as evidence to inspect, not automatic greenfield status. Check existing tokens, styles, and components first.

## Modes

Choose the mode from the surface under work, not the whole company, and persist it in the surface brief:

- **Persuade:** Landing pages, marketing, campaigns, and pricing where the visitor decides and acts.
- **Operate:** App UI, ops dashboards, HUDs, editors, admin tools, and settings where the visitor completes tasks. Load [reference/operate.md](reference/operate.md) for Operate and Read depth, including dense data and telemetry rules.
- **Read:** Docs, guides, articles, and changelogs structured for fast comprehension.
- **Experience:** Portfolios, galleries, and showcases where the artifact leads the first viewport.

## Commands

| Command | Category | Description | Reference |
|---|---|---|---|
| `craft [feature]` | Build | Deprecated alias for ordinary new-work | [reference/craft.md](reference/craft.md) |
| `shape [feature]` | Build | Plan UX and UI before code | [reference/shape.md](reference/shape.md) |
| `init` | Build | Capture durable product context in `PRODUCT.md` | [reference/init.md](reference/init.md) |
| `document` | Build | Generate `DESIGN.md` from existing project code | [reference/document.md](reference/document.md) |
| `extract [target]` | Build | Pull reusable tokens and components into the design system | [reference/extract.md](reference/extract.md) |
| `critique [target]` | Evaluate | UX design review with heuristic scoring | [reference/critique.md](reference/critique.md) |
| `audit [target]` | Evaluate | Technical checks for a11y, perf, theming, and responsive layout | [reference/audit.md](reference/audit.md), native: [reference/audit.native.md](reference/audit.native.md) |
| `polish [target]` | Refine | Final quality pass before shipping | [reference/polish.md](reference/polish.md) |
| `normalize [target]` | Refine | Local sub-command: realign drifted UI to design system tokens | [reference/normalize.md](reference/normalize.md) |
| `bolder [target]` | Refine | Amplify safe or bland designs | [reference/bolder.md](reference/bolder.md) |
| `quieter [target]` | Refine | Tone down loud or cluttered designs | [reference/quieter.md](reference/quieter.md) |
| `distill [target]` | Refine | Strip excess chrome and complexity | [reference/distill.md](reference/distill.md) |
| `harden [target]` | Refine | Cover errors, overflow, i18n, and edge cases | [reference/harden.md](reference/harden.md) |
| `onboard [target]` | Refine | Design first-run flows, empty states, and activation | [reference/onboard.md](reference/onboard.md) |
| `animate [target]` | Enhance | Add purposeful, interruptible motion | [reference/animate.md](reference/animate.md) |
| `colorize [target]` | Enhance | Add OKLCH color strategy to flat UIs | [reference/colorize.md](reference/colorize.md) |
| `typeset [target]` | Enhance | Fix typography hierarchy, scale, and fonts | [reference/typeset.md](reference/typeset.md) |
| `layout [target]` | Enhance | Fix spacing, rhythm, and visual hierarchy | [reference/layout.md](reference/layout.md) |
| `delight [target]` | Enhance | Add memorable touches where the surface earns them | [reference/delight.md](reference/delight.md) |
| `overdrive [target]` | Enhance | Push visual effects for showcase surfaces | [reference/overdrive.md](reference/overdrive.md) |
| `clarify [target]` | Fix | Improve UX copy, labels, and error text | [reference/clarify.md](reference/clarify.md) |
| `adapt [target]` | Fix | Adapt layouts across devices and viewports | [reference/adapt.md](reference/adapt.md), native: [reference/adapt.native.md](reference/adapt.native.md) |
| `optimize [target]` | Fix | Diagnose and fix UI runtime performance | [reference/optimize.md](reference/optimize.md) |
| `live` | Iterate | Pick elements in the browser and cycle variants | [reference/live.md](reference/live.md) |
| `generate [n] [action] [el]` | Iterate | Generate named element variants in the live browser | [reference/generate.md](reference/generate.md) |

## Routing and utilities

- **No argument:** Read [reference/routing.md](reference/routing.md) and present the context-aware menu. Never run a command automatically.
- **Explicit or implied command:** Load its reference (or native variant for `ios`, `android`, or `adaptive`) and execute it. Ask once if two commands fit equally.
- **Aliases:** `teach` routes to `init`. `arrange` routes to `layout`. `craft` routes to `new-work`. `normalize` routes to [reference/normalize.md](reference/normalize.md).
- **General design work:** If `PRODUCT.md` is missing on a new surface or replacement world, run `init` then `new-work`. Narrow refinements edit incumbent code as `impeccable context` directs and offer `init` afterward.
- **Pin or unpin shortcuts:** Run `<skill-base-dir>/scripts/impeccable pin <pin|unpin> <command>` to create or remove standalone `/<command>` shortcuts.
- **Hooks:** Run `/kimpeccable hooks <on|off|status|ignore-rule|ignore-file|ignore-value|reset>` using [reference/hooks.md](reference/hooks.md).
- **Doctor:** Run `/kimpeccable doctor` using [reference/doctor.md](reference/doctor.md) to check drift in `PRODUCT.md`, `DESIGN.md`, config, and hooks. Never repair drift as a side effect of a design task unless the user asks.
- **Foundations:** Run `/kimpeccable foundations [id]` using [reference/foundations.md](reference/foundations.md) for product foundation checks.

See [reference/ATTRIBUTION.md](reference/ATTRIBUTION.md) for upstream licenses and credits.

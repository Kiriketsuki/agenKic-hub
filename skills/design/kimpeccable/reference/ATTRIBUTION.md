# Attribution and Licenses

`kimpeccable` is a fork of upstream `impeccable` combined with distilled design-engineering rules from permissive open-source repositories.

## Upstream Base: `pbakaus/impeccable` (Apache-2.0)

- **Source**: https://github.com/pbakaus/impeccable (tag `skill-v4.13.2`, engine `0.1.36`)
- **Author**: Paul Bakaus (originally based on Anthropic's `frontend-design` skill)
- **License**: Apache License, Version 2.0 (http://www.apache.org/licenses/LICENSE-2.0)
- **Modifications in this fork**:
  - Renamed skill entry point to `kimpeccable` and updated internal `.claude/skills/impeccable` script paths to `.claude/skills/kimpeccable`.
  - Rewrote `SKILL.md` in plain STE house style and added companion links to `taste-extract`, `ui-polish-loop`, and `kiconmaker`.
  - Restored local `kimpeccable` customizations: `reference/normalize.md`, `colorize.md` OKLCH and tinted-neutral rules, and `typeset.md` reflex-font ban and selection procedure.
  - Extended `reference/craft-floor.md`, `reference/operate.md`, `reference/animate.md`, `reference/audit.md`, `reference/typeset.md`, and `reference/harden.md` with the anti-slop ban list, craft rules, accessibility rules, and dense ops dashboard and HUD guidance listed below.

## Incorporated Rules & Credits

### `jakubkrehel/make-interfaces-feel-better` (MIT)
- **Source**: https://github.com/jakubkrehel/make-interfaces-feel-better
- **License**: MIT License, Copyright (c) 2026 Jakub Krehel
- **What was folded in**: Concentric border radius, optical over geometric alignment, layered shadow elevation vs structural borders, pure neutral inset image outlines, `scale(0.96)` press feedback, `initial={false}` on load, `text-wrap: balance`/`pretty`, root font smoothing, `tabular-nums`, `transition: all` ban, icon stroke-to-text weight matching, and `currentColor` icon state rules.

### `vercel-labs/web-interface-guidelines` (MIT)
- **Source**: https://github.com/vercel-labs/web-interface-guidelines
- **License**: MIT License, Copyright (c) 2025 Vercel Labs
- **What was folded in**: Keyboard-first WAI-ARIA APG, unobscured `:focus-visible` rings, hit-target floors and label/control dead-zone rules, mobile 16px input rule without disabling zoom, `touch-action: manipulation`, `overscroll-behavior: contain`, form paste/submit/error-focus ergonomics, URL state reflection, `<a>` vs `<div onClick>`, optimistic UI + destructive confirmation, polite `aria-live`, `scroll-margin-top`, `color-scheme: dark` + Windows `<select>` fix, and list virtualization threshold (>50 items).

### `emilkowalski/skills` (MIT)
- **Source**: https://github.com/emilkowalski/skills
- **License**: MIT License, Copyright (c) 2026 Emil Kowalski
- **What was folded in**: Frequency-based animation budget (zero motion on keyboard/100+/day actions), custom `ease-out` curves and `ease-in` ban, sub-300ms UI rule, trigger `transform-origin`, never `scale(0)`, interruptible transitions/springs over keyframes, and `@media (hover: hover) and (pointer: fine)` hover gating.

### Anti-Slop Ban List & Multi-Width Discipline
- **Anti-slop ban list**: Adapted from `@hewarsaber`'s published Claude UI anti-slop tell list (14 tells: eyebrow text, pulse icons, glowing text, purple gradients, 3 identical feature cards, fake hero dashboards, emojis as chrome, Lucide icon spam, arbitrary serif+sans mixing, decorative section separators, walls of text, `01 /` section numbering, "Ink/Paper/Ember" cliché names, and Sarah/Marcus Chen fake names).
- **Multi-width finish discipline & violet ban**: Informed by `Leonxlnx/taste-skill` (MIT, Copyright (c) 2026 Leonxlnx).

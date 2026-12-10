# DESIGN.md Freeze Contract

Adapted from `ibelick/skills/create-design-md` (MIT, Copyright (c) 2026 Julien Thibeaut).

Use this contract when freezing an extracted `taste/<slug>/` canvas or an audited product codebase into a durable `DESIGN.md` file that `kimpeccable` and downstream coding agents read before every UI task.

## Boundaries

- Modify only `DESIGN.md`. Never edit product source, dependencies, or config during a freeze.
- Record the governing design language, not every one-off utility value found on a page.
- Label any URL-reconstructed document explicitly as a reconstructed draft.

## Three-Proof Gate (URL / Reference Mode)

Include a token or rule in `DESIGN.md` only when all three hold:

1. **Observation**: Measured via computed styles, loaded CSS, or verified specimen extraction.
2. **Basis**: Confirmed in governing CSS/tokens or recurring across sampled surfaces.
3. **Consequence**: Changes a concrete implementation decision for downstream UI code.

Omit guessed values, single-occurrence styles, and vague prose ("clean and modern", "use good judgment").

## Frontmatter Schema

Start with minimal YAML frontmatter using flat, export-safe token keys (`^[a-zA-Z0-9][a-zA-Z0-9-]*$`):

```yaml
---
version: alpha
name: "<Product or Surface Name>"
description: "<One-line design direction>"
colors:
  background-primary: "#0b0b0c"
  surface-panel: "#121214"
  foreground-primary: "#ededed"
  foreground-muted: "#a1a1a1"
  border-subtle: "rgba(255, 255, 255, 0.08)"
  accent-primary: "#00baba"
typography:
  sans:
    fontFamily: "Plus Jakarta Sans"
  mono:
    fontFamily: "JetBrains Mono"
  display:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "44px"
    lineHeight: "46px"
    fontWeight: 500
    letterSpacing: "-0.025em"
rounded:
  control: "6px"
  panel: "10px"
spacing:
  grid: "4px"
  panel: "16px"
---
```

Schema rules:
- `colors`, `rounded`, and `spacing` are flat mappings (no nested objects).
- `typography` maps named roles to mappings containing only canonical fields: `fontFamily`, `fontSize`, `lineHeight`, `fontWeight`, `letterSpacing`. Never emit scalar typography entries like `sans: Inter`.
- If the source has alternate themes (light and dark), document the default theme in frontmatter and preserve exact alternate-theme values in a `## Themes` table unless the installed `@google/design.md` spec supports `themes`.

## Required Sections (in order, include only supported sections)

1. `## Overview` — Product purpose and evidenced design direction only (no file inventories).
2. `## Colors` — Role assignments and contrast/tint rules.
3. `## Themes` — Alternate-theme table when light and dark both apply.
4. `## Typography` — Scale intent, tabular numerals for live metrics/tables, wrapping rules.
5. `## Layout` — Proportions, density, responsive collapse rules.
6. `## Elevation & Depth` — Shadows vs borders, concentric radius contract.
7. `## Shapes` — Radius or chamfer rules.
8. `## Components` — Recurring primitive treatments across screens.
9. `## Do's and Don'ts` — Explicit rules and anti-slop bans.

## Optional Validation

When `@google/design.md` is available in the environment, validate before reporting:

```bash
npx @google/design.md lint DESIGN.md
npx @google/design.md export --format css-tailwind DESIGN.md
```

Verify that every populated frontmatter category emits output tokens (`--color-*`, `--font-*`, `--text-*`, `--radius-*`, `--spacing-*`) and delete any temporary exported files afterward.

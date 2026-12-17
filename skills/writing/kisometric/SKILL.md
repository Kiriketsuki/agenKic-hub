---
name: kisometric
description: "Builds accurate isometric technical drawings in SVG from world coordinates using a zero-dependency projection kernel, portable OKLab themes, and an automated lint-and-render CLI. Covers rounded enclosures, cutaways, rising parts, multi-axis cylinders, concave extrusions, wedges, 3D routed connectors, dimension callouts, hatch fills, collision-free labels, and state-driven motion. Use when drawing servers, hardware, enclosures, infrastructure, exploded stacks, or data-driven isometric diagrams. Not for 2D product UI icons (use kiconmaker) or general HTML architecture diagrams (use visual-explainer)."
---

# kisometric

Draw technical subjects as crisp isometric SVG illustrations backed by world-space geometry, portable CSS themes, and automated visual checks. Everything starts from world units (`x`, `y`, `z`) and ends with a rendered PNG check.

## Boundaries

- Use `kiconmaker` for 2D UI icons built from `icons.toml`.
- Use `visual-explainer` for web pages, flowcharts, and HTML architecture explainers.
- Use `kisometric` for 3D isometric hardware, enclosures, exploded mechanical or system stacks, cutaways, and state-driven technical diagrams.

## Hard rules

1. **Project every point.** Compute every vertex with `iso(x, y, z)` and every circle with `ring()`. Hand-typed screen coordinates drift on the next layout change.
2. **Keep one stroke weight.** Bake scale and origin into `createIso()` via `fit()`. Never wrap geometry in `scale(...)` without `vector-effect="non-scaling-stroke"`.
3. **Keep styles portable across renderers.** Static SVG engines (`resvg`, `rsvg-convert`, PDF pipelines, Figma) paint unresolved `var(--...)` or `color-mix()` rules black. Emit static hex defaults via `createTheme()` and `themeStyles()`. Place dynamic custom-property overrides inside `@supports`.
4. **Preserve top-down lighting polarity.** Light shines from above, with `top` brightest, `left` (+y) medium, and `right` (+x) darkest. In dark mode, lift `top` and `left` above the dark surface so surfaces never invert.
5. **Sort back-to-front cleanly.** Order solids with `depthSort()` and draw concave extrusions with `renderExtrude()`. Paint connectors before the solids they enter.
6. **Frame everything from bounds.** Pass all boxes, cylinders, and directional margins (for callouts or dimensions) to `fit()`, then arrange labels with `layoutCallouts()`.
7. **Lint and look at the PNG.** Run `kisometric lint`. Then inspect `kisometric sheet` PNG output across light, dark, zoom, and data states before reporting.

## World coordinate convention

- `+x` runs down-right on screen (`cos 30 deg`, `+0.5`).
- `+y` runs down-left on screen (`-cos 30 deg`, `+0.5`).
- `+z` points straight up on screen (`0`, `-1`).
- The viewer looks from `(+1, +1, +1)` toward the origin. The visible faces of an axis-aligned box are `top` (`+z`), `left` (`+y`), and `right` (`+x`).
- Choose units so the longest primary assembly spans roughly `100` to `250` units, with the primary front or readable panel facing `+y` (`left`).

## CLI and kernel resolution

Both scripts sit beside this skill with zero third-party dependencies on Node 20 or later:

```bash
KISOMETRIC_CLI="skills/writing/kisometric/scripts/kisometric.mjs"
if [ ! -f "$KISOMETRIC_CLI" ]; then
  KISOMETRIC_CLI="$HOME/.claude/skills/kisometric/scripts/kisometric.mjs"
fi
node "$KISOMETRIC_CLI" --help
```

| Command | Purpose |
|---|---|
| `lint <svg\|scene.mjs> [--state <json>] [--strict] [--json]` | Checks structure, CSS portability, OKLab luminance polarity, viewBox clipping, label overlaps, stroke scaling, `url(#id)` targets, minimum part size, and 3D box intersections. |
| `render <svg\|scene.mjs> -o <out.png> [--scale 2] [--bg #hex] [--theme light\|dark] [--state <json>]` | Auto-selects `resvg`, `rsvg-convert`, or headless Chromium to write a PNG with resolved system fonts. |
| `sheet <svg\|scene.mjs> -o <out.png> [--states <json-array>] [--zoom x,y,w,h]` | Builds an isolated contact sheet combining Light 1x, Dark 1x, 2x detail zoom, and optional state tiles. |
| `demo -o <dir>` | Writes light/dark SVGs and a 6-panel contact sheet from the worked `assets/demo-rack.mjs` scene. |

## Reference files

| File | Read when |
|---|---|
| `references/geometry-api.md` | Writing geometry or composing boxes, cutaways, cylinders along `x`/`y`/`z`, wedges, routed conduits, CAD dimensions, hatch patterns, and callout layouts. |
| `references/styling-and-themes.md` | Wiring host page tokens (`--iso-surface`, `--iso-ink`, `--iso-accent`), custom dark palettes, or troubleshooting renderer differences. |
| `references/motion.md` | Adding single-SVG world-axis animation, rising parts, exploded assembly stages, or reduced-motion rules. |

## Drawing workflow

1. **Specify the data mapping.** List each part and state what controls it. For example, active drives rise above their slots and take the accent fill.
2. **Block solids and check collisions.** Define `{ x, y, z, w, d, h }` boxes and cylinder specs, then inspect `detectIntersections()` before adding fine etching.
3. **Frame with directional margins.** Reserve space for top callout rows or front dimensions in `fit(boxes, { width, pad, margins })`.
4. **Render solids back-to-front.** Use `renderSolid()`, `renderExtrude()`, `openBox()`, `cutawayParts()`, and `rising()` clips for interiors.
5. **Lay out callouts and dimensions.** Use `layoutCallouts()` to prevent label collisions and `dimension()` for parallel aligned measurements.
6. **Verify mechanically and visually.** Run `kisometric lint --strict`, generate `kisometric sheet`, and open the PNG file directly. Confirm arcs, seams, contrast, and typography before reporting.

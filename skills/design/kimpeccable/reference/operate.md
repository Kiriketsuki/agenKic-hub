# Operate mode depth (and Read notes)

When design SERVES the product: app UIs, admin dashboards, settings panels, data tables, tools, authenticated surfaces, anything where the user is in a task. The essentials live in SKILL.md's modes and [craft-floor.md](craft-floor.md); this file is extended depth, written for Operate surfaces. Read surfaces (docs, guides, long-form) take SKILL.md's Read mode plus this file's typography and consistency rules; their prose measure and navigation matter more than component density.

## The product slop test

Familiarity is often a feature here. The test is whether a category-fluent user can trust the interface immediately or must pause at every subtly-off component.

Product UI's failure mode isn't flatness, it's strangeness without purpose: over-decorated buttons, mismatched form controls, gratuitous motion, display fonts where labels should be, invented affordances for standard tasks. The bar is earned familiarity. The tool should disappear into the task.

## Typography

- **One family is often right.** Product UIs don't need display/body pairing. A well-tuned sans carries headings, buttons, labels, body, data.
- **Fixed rem scale, not fluid.** Clamp-sized headings don't serve product UI. Users view at consistent DPI, and a fluid h1 that shrinks in a sidebar looks worse, not better.
- **Tighter scale ratio.** 1.125–1.2 between steps is typical. More type elements here than on brand surfaces; exaggerated contrast creates noise.
- **Line length still applies for prose** (65–75ch). Data and compact UI can run denser; tables at 120ch+ are fine.

## Color

Product defaults to Restrained. A single surface can earn Committed (a dashboard where one category color carries a report, an onboarding flow with a drenched welcome screen), but Restrained is the floor.

- State-rich semantic vocabulary: hover, focus, active, disabled, selected, loading, error, warning, success, info. Standardize these.
- Accent color used for primary actions, current selection, and state indicators only, not decoration.
- A second neutral layer for sidebars, toolbars, and panels (slightly cooler or warmer than the content surface).

## Layout

- Responsive behavior is structural (collapse sidebar, responsive table, breakpoint-driven columns), not fluid typography.

## Components

Every interactive component has: default, hover, focus, active, disabled, loading, error. Don't ship with half of these.

- Skeleton states for loading, not spinners in the middle of content.
- Empty states that teach the interface, not "nothing here."
- Consistent affordances across the surface. Same button shape. Same form-control vocabulary. Same icon style.
- Overlays escape their container. An absolutely positioned dropdown inside an `overflow: hidden` or `overflow: auto` ancestor gets clipped; reach for `<dialog>`, the popover API, `position: fixed`, or a portal.

## Motion

- 150–250 ms on most transitions. Users are in flow; don't make them wait for choreography.
- Motion conveys state, not decoration. State change, feedback, loading, reveal: nothing else.
- No orchestrated page-load sequences. Product loads into a task; users don't want to watch it load.

## Product constraints

- Decorative motion that doesn't convey state.
- Inconsistent component vocabulary across screens. If the "save" button looks different in two places, one is wrong.
- Display fonts in UI labels, buttons, data.
- Reinventing standard affordances for flavor (custom scrollbars, weird form controls, non-standard modals).
- Heavy color or full-saturation accents on inactive states.
- Modal as first thought. Modals are usually laziness. Exhaust inline / progressive alternatives first.

## Product permissions

Product can afford things brand surfaces can't.

- System fonts and familiar sans defaults.
- Standard navigation patterns: top bar + side nav, breadcrumbs, tabs, command palettes.
- Density. Tables with many rows, panels with many labels, dense information when users need it.
- Consistency over surprise. The same visual vocabulary screen to screen is a virtue; delight is saved for moments, not pages.

---

## Dense ops dashboards & HUDs (kimpeccable fork)

Operations consoles, fleet monitors, telemetry views, and HUDs run under live updates, high density, and sometimes outdoor or tablet conditions. Enforce these rules on every Operate dashboard or HUD:

- **Tabular numbers with reserved width**: Apply `font-variant-numeric: tabular-nums` to every live count, ETA, timer, speed, battery level, latency, and numeric table cell. Pair changing values with a `min-width` in `ch` (or right-alignment at row end) so transitions like `9 -> 10` or `9m -> 10m` never shift neighboring labels.
- **Redundant status cues**: Never signal operational state (nominal, degraded, fault, offline, paused) by color alone. Pair every semantic color with an icon, distinct shape, or concise status label so states hold up under outdoor glare and color-vision deficiency.
- **Zero animation on operator loops**: Keyboard shortcuts, tab switches, row selection, filter toggles, and 100+/day actions get zero animation. Routine state feedback stays crisp (100–200ms `ease-out`). Never block an operator with page-load choreography or staggered dashboard entrances.
- **Stable dense tables and lists**: Use `table-layout: fixed` with explicit column widths so live data or sorting never reflows columns. Put `min-width: 0` on flex/grid text slots (`minmax(0, 1fr)` in grid) and `flex-shrink: 0` on status badges, icons, and trailing action menus. Virtualize or paginate lists above 50–100 rows. During filter/sort/poll refresh, keep previous rows visible (`keepPreviousData`) with a quiet pending indicator instead of collapsing the table to a spinner.
- **Anti-flicker loading**: Delay spinners 150–300ms before showing them; once shown, hold for 300–500ms minimum so fast polls never strobe.
- **Worst-case operational data**: Verify long asset, vehicle, site, and operator names; unbreakable IDs, UUIDs, and file paths (middle-truncate when the suffix distinguishes items); 0, 1, and 1,000+ item counts (`Intl.PluralRules`, `Intl.NumberFormat`); `null`/`NaN`/stale telemetry timestamps; and full touch targets with zero hover-only actions (`•••` menus must remain reachable on touch/tablet).
- **Browser QA handoff**: After building or refining a dense dashboard or HUD, run `/ui-polish-loop` to stress-test worst-case data, cold-load layout shift, touch behavior, motion discipline, and screenshot every state.

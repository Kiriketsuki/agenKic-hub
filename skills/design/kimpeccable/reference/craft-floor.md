# Craft floor

Load this after the direction is settled, and build without announcing the checklist. A pinned brief or the committed visual world overrides anything here except a line marked as a ban; your own habit does not. When the design hook is active it already enforces the mechanical checks below as you edit: act on its findings instead of re-auditing each rule.

## Verify

Each of these is a check on the built result, not an intention. Run them together in each batched look at the render (on the web, one `.claude/skills/kimpeccable/scripts/impeccable shot <page or url>`), not as separate screenshot trips; the checks share one render.

- **Contrast:** body and placeholder text ≥4.5:1, large text ≥3:1. On colored surfaces tint secondary text from that hue or the foreground; never gray.
- **Depth:** shadows carry an offset and a soft blur. A zero-offset colored halo is decoration.
- **Spacing:** tight groups, generous separation, more space above a heading than below it. Read the computed values.
- **Type:** body measure 65–75ch, display max 6rem, tracking floor -0.04em, balanced headings, obvious scale and weight steps. Run the real copy at every breakpoint and fix what overflows.
- **Motion:** one authored moment, not scattered effects and not one identical entrance on every section. Exponential ease-out from an already-visible default. Reach past transform and opacity: blur, backdrop-filter, clip-path, mask, and shadow belong to the palette when they stay smooth.
- **States:** hover, disabled, loading, error, empty. Plus real content, working controls, responsive composition, keyboard focus.
- **Browser surfaces:** the parts you did not draw still carry the design. Text selection, the caret, custom scrollbars, focus rings, underline offset, and the numerals in tabular data all ship with browser defaults that belong to no design system. Theme them from the palette. This is the cheapest signal that a page was built rather than assembled, and the one models skip most reliably.
- **Copy:** the product's own language. Controls name their action; errors name the problem and the recovery.
- **Coverage:** every brief requirement present and findable within seconds.

## Refuse

These are the category's defaults, not bans: the brief's own words can earn any of them. Reaching for one when the axis is free means you were not deciding; recognizing that means rewriting the element, not softening it.

Page scaffolds:

- Same-size cards of icon plus heading plus text as the page structure. Cards are the lazy container; nested cards are always wrong.
- The hero-metric template: big number, small label, supporting stats, accent.
- A kicker or eyebrow above a heading. This one is a ban, not a default: no brief earns it back. The heading carries its own weight; delete the label and let the heading speak.
- Section numbers (01 / 02 / 03) unless the sequence itself carries information the reader needs.
- A modal for a task that needs neither interruption nor protected focus.

Surface habits:

- Gradient text. Emphasis comes from weight or size.
- Glass and blur as decoration rather than as a specific effect.
- A bar down one side of a rounded box (a one-sided border, inset shadow or pseudo-element), any colour or state. Use a full border, a tint, or a leading icon or label.
- Hard offset shadows (`box-shadow: 4px 4px 0`) outside a world that is actually neobrutalist. The zero-blur block shadow is a costume, not a depth system; a world that did not choose it never earns it as a default.
- Sparklines, progress rings, and soft-shadowed rounded rectangles standing in for content.
- Monospace as a costume for "technical" rather than for code, data, or measurement.
- A system display face (Impact, Arial Black, the platform sans) as the display voice of an own-world page. Source and self-host a face whose character matches the approved lettering (Google: `.claude/skills/kimpeccable/scripts/impeccable font-fetch <Family>`); the closest installed font is a failure, not a fallback.
- Unicode glyphs or emoji standing in for an icon system. Icons are drawn, from a real library or authored SVG, in one consistent stroke and weight.
- Geometric masks standing in for organic contours. A circle, polygon, or radial-gradient cutout approximating a photographic subject's edge is the cheap version of the effect and reads worse than omitting it. Derive an alpha matte from the actual image, or produce a cut-out asset.
- Light or dark picked by category. Pick it from the use scene: who, where, under what ambient light.

The floor holds the mechanics; it never picks the direction. With every check green, spend the page on the committed world, and when torn between refined and committed, commit.

---

## Local additions (kimpeccable fork)

### Hard anti-slop ban list (credit: `@hewarsaber`, `Leonxlnx/taste-skill`)

Any unpinned hit below fails review and must be removed before shipping:

- **Purple or violet gradients and default violet accents** (unless explicitly pinned by the user brief or brand tokens).
- **3 identical feature cards** in a generic row (icon + heading + short paragraph template).
- **Eyebrow text and kicker pills** floating above section headings (`NEW`, `FEATURES`, small uppercase mono labels).
- **Pulsing indicator dots or icons** used as decoration (`animate-pulse` on status pills or marketing badges).
- **Glowing text and zero-offset neon halos** (`text-shadow` / `box-shadow: 0 0 20px <accent>`).
- **Emojis used as UI chrome** instead of real icons.
- **Lucide / stock icon spam** (placing an icon badge on every heading, card, or bullet).
- **Fake hero dashboards** (invented KPI tiles or generic chart art standing in for the real product UI).
- **Walls of text** on marketing or app surfaces where scannable structure belongs.
- **Arbitrary serif + sans mixing** (e.g., thin italic serif accent words dropped into generic sans headings).
- **Decorative section separators** (ornamental dividers, gradient hairlines) and **`01 / 02 / 03` section numbering** when sequence carries no meaning.
- **Cliché placeholder naming**: palette/theme names like `"Ink / Paper / Ember"` and LLM stock personas like `"Sarah Chen"`, `"Marcus Chen"`, `"Elena Vance"`, or `"Acme Corp"`.

### Surface & optical craft (credit: `jakubkrehel/make-interfaces-feel-better`, MIT)

- **Concentric border radius**: Nested rounded containers must satisfy `outerRadius = innerRadius + padding` (for padding ≤ 24px; above 24px treat surfaces independently). Never put the same radius on parent and child.
- **Optical over geometric alignment**: On buttons with text + icon, set `icon-side padding = text-side padding - 2px`. Shift triangular play icons ~2px right; optically center asymmetric icons (stars, carets, arrows) in the SVG viewBox.
- **Shadows for elevation, borders for structure**: Use layered transparent `box-shadow` for elevated cards/buttons (`0 0 0 1px oklch(0 0 0 / 0.06), 0 1px 2px -1px oklch(0 0 0 / 0.06), 0 2px 4px 0px oklch(0 0 0 / 0.04)` in light mode; `0 0 0 1px oklch(1 0 0 / 0.08)` in dark mode). Keep real `border` for dividers, table gridlines, form outlines, and selected/focus states.
- **Neutral inset image outlines**: Apply `outline: 1px solid oklch(0 0 0 / 0.1); outline-offset: -1px;` in light mode and `oklch(1 0 0 / 0.1)` in dark mode. Never tint image outlines with slate, zinc, or brand hues.
- **Icon stroke & state discipline**: Match icon stroke weight to adjacent text (`1.5px` beside 400 regular, `2px` beside 600 semibold; one stroke weight per icon set). Use one `currentColor` SVG recolored via CSS states (outline default, fill for active state).
- **Typography rendering**: Apply `-webkit-font-smoothing: antialiased` once on `html`. Use `text-wrap: balance` on headings (≤ 6 lines) and `text-wrap: pretty` on short-to-medium paragraphs. Apply `font-variant-numeric: tabular-nums` to all live/dynamic numbers, timers, ETAs, prices, and numeric table columns.

### Interaction & accessibility floor (credit: `vercel-labs/web-interface-guidelines`, MIT)

- **Keyboard & focus**: Full WAI-ARIA APG keyboard support; visible `:focus-visible` rings never obscured by sticky/fixed headers (`scroll-margin-top` on anchor targets); never `outline: none` without a visible replacement.
- **Hit targets & touch**: ≥ 44×44px on touch/mobile, ≥ 24px WCAG AA floor (≥ 40px preferred in dense desktop UI); expand undersized controls with a `::after` pseudo-element without overlapping neighbors. Zero dead zones between labels and checkboxes/radios.
- **Mobile & scroll ergonomics**: Mobile `<input>`/`<textarea>`/`<select>` font-size ≥ 16px (never `user-scalable=no` or `maximum-scale=1`); `touch-action: manipulation` on interactive controls; `overscroll-behavior: contain` inside modals, drawers, and inner scroll containers; gate `:hover` rules behind `@media (hover: hover) and (pointer: fine)`.
- **Forms**: Hydration-safe inputs; never block paste; Enter submits focused input and Cmd/Ctrl+Enter submits `<textarea>`; keep submit enabled until request starts, then disable with spinner while preserving the label; inline errors next to fields and focus first error on submit; warn on unsaved changes before navigation.
- **Navigation & state**: Reflect filters, tabs, pagination, and expanded panels in the URL; use `<a>`/`<Link>` for navigation (never `<div onClick>`); confirm destructive actions or offer Undo; announce toasts and inline errors via polite `aria-live`.
- **Dark mode & platform polish**: Set `color-scheme: dark` on `<html>` for dark themes and set explicit `background-color` and `color` on native `<select>` elements (prevents white-on-white menus on Windows).
- **Motion discipline**: Never use `transition: all` (list exact properties). Never animate from `scale(0)` (start at `scale(0.9–0.95)` + opacity). Use subtle press feedback `scale(0.96)`–`scale(0.97)` (never `< 0.95`). Use `initial={false}` on `AnimatePresence` to skip entrance animation on first render. Use `will-change` sparingly only when stutter is observed. Zero animation on keyboard shortcuts and 100+/day actions.
- **Component reuse**: Prefer existing design-system or stack component primitives re-skinned with `DESIGN.md` tokens over hand-coded one-off widgets. Never introduce a second styling system to apply a polish fix.

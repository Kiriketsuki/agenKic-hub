# Styling and themes

Isometric technical line art depends on restrained tonal contrast so edges carry shape and a single accent highlights data-driven state.

## OKLab tonal ladder

`createTheme({ surface, ink, accent, mode = 'auto' })` computes perceptual OKLab mixes that always satisfy `L(top) > L(left) > L(right)`:

- **Light mode** keeps `top` equal to `surface`, mixes `left` 4% toward `ink`, and mixes `right` 9% toward `ink`.
- **Dark mode** lifts `top` 13% toward `ink`, lifts `left` 6.5% toward `ink`, and sets `right` equal to `surface`, preventing dark surfaces from reading lit from beneath.
- **Accent state** (`.on`, `.partial`) reserves color strictly for stateful elements such as active drives or status LEDs. If an input accent sits too close in lightness to `surface`, `createTheme()` pulls the internal fill ramp toward `ink` while retaining crisp stroke contrast.

## Static portability and live CSS tokens

Static SVG engines (`resvg`, `rsvg-convert`, Cairo/Librsvg PDF exporters, and image previewers) do not resolve `var(--...)` or `color-mix(in oklab, ...)`. They fall back to solid black fills when CSS variables appear on base rules.

`themeStyles(theme, { liveTokens = true, strokeWidth = 1, fontSize = 11 })` solves both environments cleanly:

1. **Base rules** use pre-computed hex values (`fill: #f5f5f5`) and explicit `font-size` + `font-family` properties (`resvg` rejects `font:` shorthand with line-height).
2. **`@supports (color: color-mix(in oklab, white, black))`** wraps dynamic `--iso-surface`, `--iso-ink`, and `--iso-accent` rules so modern browsers respond live to host design tokens without breaking static tools.

Pass `{ liveTokens: false }` when exporting strict static assets to omit `@supports` blocks completely.

## Integrating into a host stylesheet

Override tokens directly on the `.iso` element or an ancestor container in modern browsers:

```css
.panel-dark .iso {
  --iso-surface: var(--bg-card);
  --iso-ink: var(--text-primary);
  --iso-accent: var(--accent-primary);
}
```

When switching a static render to dark mode, call `createTheme({ mode: 'dark', surface, ink, accent })` rather than swapping only background color so top-down luminance ordering stays intact.

# Layout Shift Catalog

Adapted from `emilkowalski/skills/fix-layout-shift/CATALOG.md` (MIT, Copyright (c) 2026 Emil Kowalski) and extended with anti-flicker loading and dense dashboard rules.

Core principle: **make the final size known before the content arrives.** Never mask a layout shift by hiding, delaying, or fading content in.

## Measurement Harness Recipe (Playwright + CDP)

When Playwright and Chrome are available, measure every route cold at `390x844` (`isMobile: true, hasTouch: true`, 4x CPU throttle) and `1440x900` with `Network.setCacheDisabled(true)` and Slow 4G throttling (562.5 ms latency, 1.6 Mbps down, 750 Kbps up):

```js
// Inject with page.addInitScript before navigation
() => {
  window.__shifts = [];
  new PerformanceObserver((list) => {
    for (const e of list.getEntries()) {
      window.__shifts.push({
        t: Math.round(e.startTime),
        value: e.value,
        afterInput: e.hadRecentInput,
        sources: e.sources.map((s) => ({
          tag: s.node?.tagName,
          id: s.node?.id || null,
          from: s.previousRect,
          to: s.currentRect,
        })),
      });
    }
  }).observe({ type: "layout-shift", buffered: true });
};
```

Wait for `load`, then `networkidle`, then 3 extra seconds for late shifts. Always inspect visual captures too: the Layout Instability API misses `transform` shifts, in-place text jitter that does not move siblings, and cross-origin iframe shifts.

## Causes and Fixes

### Fonts
- **Fallback mismatch**: Define a metric-matched fallback `@font-face` (`size-adjust`, `ascent-override`, `descent-override`, `line-gap-override`) or use `next/font` / `fontaine` / Capsize.
- **Late display font or bold weight**: Preload above-fold `.woff2` files (`<link rel="preload" as="font" type="font/woff2" crossorigin>`) or use a variable font.
- **Icon font flash**: Replace icon fonts with inline SVGs carrying explicit `width` and `height`.

### Images, video, and embeds
- Set intrinsic `width` and `height` attributes on every `<img>` (with `max-width: 100%; height: auto` in CSS).
- Size avatar wrappers explicitly so initials/icon fallbacks and loaded images share the exact same box.
- Set `aspect-ratio` on videos, iframes, and carousels; set `min-height` on third-party embed wrappers.

### Async data, tables, and skeletons
- **Conditional banners/blocks**: Reserve height before load, render on the server, or place as a fixed overlay so interactive buttons never jump down.
- **Refetch / filter / sort collapse**: Keep previous rows rendered (`keepPreviousData`) with a subtle pending indicator instead of collapsing to a spinner.
- **Dense tables**: Set `table-layout: fixed` with explicit column widths so live updates or sorting never resize columns.
- **Skeleton parity**: Size skeleton text bars to `line-height` (not `font-size`), match expected row counts, and render the real row component in a `loading` state so padding never drifts.
- **Anti-flicker spinners**: Delay showing a spinner by **150–300 ms** so fast requests never flash; once visible, keep it visible for at least **300–500 ms** so users can register it without strobing.

### Dynamic text, numbers, and interactive states
- **Live numbers / ETAs / counters**: Use `font-variant-numeric: tabular-nums` plus `min-width` in `ch` (or right alignment) so `9 -> 10` or `9m -> 10m` never shifts neighbors.
- **Dynamic button labels (`Save` -> `Saving…` -> `Saved`)**: Stack all label variants in one `display: inline-grid` cell (`grid-area: 1 / 1`) and toggle `visibility: hidden` on inactive labels so button width stays constant. Keep label text `visibility: hidden` behind loading spinners.
- **Hover / active bolding**: Reserve bold width with a zero-height hidden `::after` pseudo-element (`content: attr(data-text); font-weight: 600; visibility: hidden; height: 0; overflow: hidden;`).
- **Hover / focus border jump**: Keep a transparent border at rest and color it on focus/hover, or use `outline` / `box-shadow`.
- **Form validation errors**: Reserve one line below inputs or show a summary above the form so submitting does not push the submit button away.

### Scrollbars, viewports, and hydration
- **Scrollbar appearance / dialog scroll-lock**: Set `scrollbar-gutter: stable` on `html` and test with OS scrollbars set to Always Visible (catches Windows layout jumps hidden by macOS overlay scrollbars).
- **Mobile viewports**: Use `100svh` for stable heroes, `100dvh` for app shells/sheets, and `width: 100%` (never `100vw`, which includes scrollbar width).
- **Hydration swaps**: Resolve theme with an inline blocking `<head>` script setting `data-theme`, read sidebar/auth layout state server-side or reserve exact placeholders, and guard locale-dependent date/number formatting against SSR mismatch.
- **Sticky headers & anchors**: Keep sticky header in-flow height constant (scale inner contents with `transform` if needed) and add `scroll-margin-top` to anchor headings.

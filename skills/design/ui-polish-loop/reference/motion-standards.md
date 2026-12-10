# Motion Standards Reference

Adapted from `emilkowalski/skills/review-animations/STANDARDS.md` (MIT, Copyright (c) 2026 Emil Kowalski) and `jakubkrehel/make-interfaces-feel-better/animations.md` (MIT, Copyright (c) 2026 Jakub Krehel).

Cite exact values from this table in every Step 4 finding.

## 1. Frequency Budget

| Interaction frequency | Motion decision |
| --- | --- |
| 100+ times/day (keyboard shortcuts, command palette, ops tabs, row selection) | **Zero animation.** Instant response only. |
| Tens of times/day (hover cues, list navigation, filter chips) | Remove or cap at ≤ 150 ms opacity/color only. |
| Occasional (modals, drawers, toasts, popovers) | Standard purposeful transition. |
| Rare / first-time (onboarding, empty-to-populated, rare celebration) | Deliberate delight allowed. |

## 2. Easing Curves

- Entering or exiting UI: **`ease-out`** (starts fast, feels responsive).
- Moving or morphing on screen: **`ease-in-out`**.
- Hover or color change: **`ease`**.
- Constant progress / marquee: **`linear`**.
- **Block `ease-in` on UI interactions**: starting slow delays the exact instant the user is watching.

Prefer strong custom curves over weak CSS defaults:

```css
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);
  --ease-drawer: cubic-bezier(0.32, 0.72, 0, 1);
}
```

## 3. Duration Budgets

| Element | Target duration |
| --- | --- |
| Button press feedback | 100–160 ms |
| Tooltips, small popovers | 125–200 ms |
| Dropdowns, selects | 150–250 ms |
| Modals, drawers, sheets (exception) | 200–500 ms |
| Toasts (exception) | ~400 ms `ease` |
| Marketing / focal narrative | Can be longer |

Rule: **standard UI motion stays under 300 ms.** Exits should be slightly faster and softer than entrances (e.g., enter 220 ms, exit 160 ms with a small fixed `translateY`).

## 4. Physicality & Origin

- **Never animate from `scale(0)`**: start at `scale(0.9)`–`scale(0.95)` with `opacity: 0`.
- **Origin-aware popovers**: set `transform-origin` to the trigger (`var(--transform-origin)` in Base UI / Radix). Modals stay centered (`transform-origin: center`).
- **Press feedback**: `transform: scale(0.96)`–`scale(0.97)` on `:active` (never `< 0.95`).
- **Contextual icon swap**: cross-fade icons with `scale(0.25 -> 1)`, `opacity(0 -> 1)`, `blur(4px -> 0px)` using `{ type: "spring", duration: 0.3, bounce: 0 }` or CSS `cubic-bezier(0.2, 0, 0, 1)`.
- **Tooltips**: delay the first tooltip to avoid accidental triggers, then open adjacent tooltips instantaneously (`transition-duration: 0ms`) once one is open.

## 5. Interruptibility, Springs, and Performance

- Use CSS transitions or physics springs (`{ type: "spring", duration: 0.5, bounce: 0.2 }`, keep bounce ≤ 0.3 and `0` in ops UI) for rapidly triggered or gesture-driven UI so mid-flight retargeting stays smooth. Reserve `@keyframes` for one-shot staged sequences.
- Use `@starting-style` for JS-free CSS entry transitions where supported.
- **Skip animation on initial page load**: pass `initial={false}` on `AnimatePresence` (unless an intentional hero entrance is requested).
- **Never use `transition: all`**: list explicit properties (`transition: transform 180ms var(--ease-out), opacity 180ms var(--ease-out)`).
- **GPU-only properties**: prefer `transform` and `opacity` (exceptions: `clip-path` and measured accordion height). Never animate `width`, `height`, `top`, `left`, `margin`, or `padding` routinely.
- **No parent CSS-variable transform storms**: update `element.style.transform` directly during drags rather than updating an inherited `--drag-y` variable on a container with many children.
- Use `will-change` sparingly (only `transform`, `opacity`, `filter`, and only when stutter is observed). Never `will-change: all`.
- Prefer CSS > Web Animations API > JS animation libraries so animations stay off the main thread under load.

## 6. Accessibility & Touch Gating

- Honor `@media (prefers-reduced-motion: reduce)`: keep opacity and color cues that convey state, remove spatial movement and scale jumps. Never drop state feedback completely.
- Gate hover transitions behind `@media (hover: hover) and (pointer: fine)`.
- Slow down motion to 10% speed in Chrome DevTools Animations panel to spot mismatched origins, overlapping crossfades, or jerky curves.

## 7. Automatic Escalation Triggers (Block)

- `transition: all`
- `scale(0)` entrance or `ease-in` on a UI control
- Animation on a keyboard shortcut or 100+/day action
- Unjustified UI duration > 300 ms
- `transform-origin: center` on a trigger-anchored popover/dropdown/tooltip
- Non-interruptible `@keyframes` on rapidly triggered toasts or toggles
- Animating layout properties (`width`/`height`/`top`/`left`/`margin`/`padding`) without exception
- Missing `prefers-reduced-motion` handling or ungated `:hover` motion

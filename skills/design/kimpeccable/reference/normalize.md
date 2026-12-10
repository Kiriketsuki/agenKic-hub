# Normalize

Realign a drifted feature, page, or component to match the project's established design system tokens, primitives, spacing, and interaction patterns.

This is a local `kimpeccable` sub-command kept for fast design-system alignment. For a broader pre-ship quality pass, use `/kimpeccable polish`.

## 1. Establish the design system

Inspect the governing sources before changing any file:

1. Read `PRODUCT.md`, `DESIGN.md`, theme token files, shared component libraries, and neighboring screens.
2. Identify:
   - Semantic color, typography, spacing, radius, and elevation tokens
   - Shared interactive primitives (buttons, inputs, selects, dialogs, tables, badges)
   - Surface mode (especially Operate/HUD rules such as `tabular-nums`, dense table structure, and redundant status cues)
3. If a binding design-system convention is missing or ambiguous, ask instead of guessing.

## 2. Classify every drift

Audit the target and classify each deviation before editing:

- **Hard-coded value**: Raw hex color, pixel spacing, font size, or ad-hoc shadow that should reference a design token.
- **One-off component**: Custom button, modal, badge, table, or input duplicating an existing design-system primitive.
- **State or interaction drift**: Missing hover, `:focus-visible`, active, disabled, loading, empty, or error states compared to sibling screens.
- **Structural or density mismatch**: Inconsistent container widths, radii (check concentric `outerRadius = innerRadius + padding`), alignment, or dense-data formatting.

## 3. Realign systematically

Fix each dimension at the narrowest shared layer:

- **Typography**: Apply design-system font roles, weights, sizes, and line heights. Add `font-variant-numeric: tabular-nums` to dynamic counts, timers, ETAs, and numeric columns.
- **Color and theme**: Replace hard-coded colors with semantic tokens across light and dark modes. Verify contrast and non-color status cues.
- **Spacing and layout**: Align padding, gaps, and grid tracks to the project spacing scale. Ensure flex/grid text slots have `min-width: 0` and badges/actions have `flex-shrink: 0`.
- **Components**: Swap one-off implementations for shared design-system components and established props/variants.
- **Motion and interaction**: Match easing, duration, focus rings, and touch target sizes to the rest of the product. Never introduce a second styling system.

**Never:**
- Create a new one-off component when a design-system primitive exists.
- Leave hard-coded values where semantic tokens exist.
- Sacrifice accessibility or contrast to force visual uniformity.

## 4. Clean up and verify

- Delete orphaned CSS rules, unused wrapper components, and duplicate helpers made obsolete by normalization.
- Run project lint, type-check, and tests.
- Capture a screenshot of the normalized target beside a sibling screen to confirm visual consistency, then hand off to `/kimpeccable polish` or `/ui-polish-loop` if broader browser QA is needed.

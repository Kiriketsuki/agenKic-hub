# Worst-Case Data Catalog

Adapted from `emilkowalski/skills/break-ui/CATALOG.md` (MIT, Copyright (c) 2026 Emil Kowalski) and extended for operational dashboards and HUDs.

Use realistic values a real user or telemetry backend can produce, never `"aaaaaaa"` filler. Keep fake domains on `example.com`, `example.org`, or `.test`.

## People and names

| Value | What it breaks |
| --- | --- |
| `Aleksandra Wiśniewska-Kowalczyk` | Long hyphenated name with diacritics; tests line wrap and hyphen break points |
| `Christopher Alexander Montgomery III` | Long name with suffix; naive first+last initials produce `CI` |
| `Jo` / `J` | One- or two-letter names; sparse columns, tiny link targets |
| `Đặng Thị Ngọc Hân` | Stacked Vietnamese diacritics; clipped by tight `line-height` + `overflow: hidden` |
| `王秀英` | CJK with no spaces; word-split initials fail |
| `نور الهدى عبد الرحمن` | RTL script; icons and punctuation flip wrongly without `dir="auto"` |
| `👩🏽‍💻 Priya` | ZWJ emoji sequence; `.charAt(0)` or naive slicing corrupts surrogate pairs |
| *(missing)* | No display name, only email or operator ID; requires clean fallback |

## Emails, URLs, and identifiers

| Value | What it breaks |
| --- | --- |
| `bartholomew.fitzgerald@northwind-industries-holdings.example.com` | Unbreakable string; pushes sibling actions off-row without `min-width: 0` + `overflow-wrap: anywhere` |
| `a@b.test` | Shortest valid email; reveals over-allocated columns |
| `9f8e7d6c-5b4a-4c3d-8e2f-1a0b9c8d7e6f` | UUID; monospace width overflow; needs middle truncation (`9f8e…7e6f`) |
| `Q3 Board Deck - FINAL (revised) v12 [approved].pdf` | End-truncation hides version and extension; needs middle truncation |
| `https://example.com/workspaces/ops/fleet/vehicles/9f8e7d6c?tab=faults&state=active` | Long URL with query params |

## Dense ops dashboards and HUDs

| Value | What it breaks |
| --- | --- |
| Asset / route name: `Terminal-3-Baggage-Hall-East-Bay-14B-Autonomous-Tug-Unit-042` | Unbreakable hyphenated ID; blows out sidebar cards and map HUD chips |
| Mission / job ID: `MSN-20261210-T3-00009482-RETRY-03` | End-truncation makes sibling retries look identical; middle-truncate instead |
| Live ETA transitions: `0s` -> `59s` -> `1m 04s` -> `12h 45m` -> `Stale (47m ago)` | Digit count jump jitters adjacent telemetry without `tabular-nums` + `min-width` in `ch` |
| Live count transitions: `0` -> `1` -> `9` -> `10` -> `999` -> `12,480` | Badge width jumps, plural bugs (`1 vehicles`), missing separators |
| Telemetry edge values: `0.0%`, `100.0%`, `142%`, `-3%`, `NaN`, `null`, `undefined`, `1970-01-01T00:00:00Z` | Unclamped bars, literal `NaN`, epoch-zero dates |
| Simultaneous severe states: `ONLINE`, `DEGRADED`, `FAULT`, `E-STOP`, `OFFLINE`, `MAINTENANCE` | Varying badge widths; color-only pills fail under glare or color-blindness |
| 12+ alert tags or fault codes on one unit | Tag wall blows out row height; needs `+N` overflow pill |
| 1,500 live log or mission rows | Unvirtualized DOM stalls scroll and frame rate |
| Disconnected feed / stale heartbeat | Silent frozen numbers look live unless a clear stale/disconnected banner and timestamp show |

## Labels, numbers, collections, and media

- **Translation expansion**: Test 30–40% longer labels (`Benachrichtigungseinstellungen`, `Paramètres de confidentialité et de sécurité`). Never fix button widths in pixels.
- **Collections**: Always test `0` items (empty state with recovery action), `1` item (pluralization and single-card grid symmetry), exact page size vs `pageSize + 1`, and `1,000+` items (virtualization or pagination).
- **Escaping**: Pass `<script>alert(1)</script>`, `&amp;`, and `**bold**` as plain text to confirm safe escaping.
- **Media**: Test 404 image URLs (fallback to initials/icon), missing avatars, extreme panoramas (`4000x200`) and tall portraits (`200x4000`) (`object-fit: cover`), and dark logos on dark mode.
- **Environment**: Check 320 px, 390 px, narrow 280 px sidebar, 1440 px, 2560 px ultrawide, 200% browser zoom, dark mode, `dir="rtl"`, and touch-only input (no hover-only controls).

## Failure signature quick fixes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Avatar or icon squishes | Flex child shrinking | `flex-shrink: 0` |
| Text overflows flex/grid cell | Default `min-width: auto` | `min-width: 0` (`minmax(0, 1fr)` in grid) |
| Email/ID runs past container | No break opportunity | `overflow-wrap: anywhere` or middle truncation |
| Trailing action pushed off-row | Middle slot greedy | `min-width: 0` on middle, `flex-shrink: 0` on action |
| Badge wraps to two lines | Badge shrinking | `white-space: nowrap; flex-shrink: 0` |
| Avatar floats oddly beside 3-line name | `align-items: center` | `align-items: flex-start` when wrapping is allowed |
| "1 items" / raw `1284` | Hardcoded plural / raw int | `Intl.PluralRules` and `Intl.NumberFormat` |
| Updating numbers jitter | Proportional digits | `font-variant-numeric: tabular-nums` + `min-width` in `ch` |
| Truncated text unreadable | Ellipsis with no reveal | Add `title`/tooltip or full value in detail view |

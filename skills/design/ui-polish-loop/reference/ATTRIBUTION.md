# Attribution and Licenses

`ui-polish-loop` synthesizes a 5-step browser QA and polish loop from permissive open-source design-engineering skills.

## `emilkowalski/skills` and `aiforui.dev/polish` (MIT)

- **Upstream Repository**: https://github.com/emilkowalski/skills
- **Workflow Reference**: https://aiforui.dev/polish
- **Author**: Emil Kowalski (`@emilkowalski`)
- **License**: MIT License

```text
MIT License

Copyright (c) 2026 Emil Kowalski

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Additional Credited Sources (MIT)

- **`jakubkrehel/make-interfaces-feel-better`** — MIT License, Copyright (c) 2026 Jakub Krehel (https://github.com/jakubkrehel/make-interfaces-feel-better): concentric border radius, optical alignment, shadows vs borders, neutral image outlines, `scale(0.96)` press feedback, `initial={false}`, 10%-speed motion inspection, and `Before / After / Why` table structure.
- **`vercel-labs/web-interface-guidelines`** — MIT License, Copyright (c) 2025 Vercel Labs (https://github.com/vercel-labs/web-interface-guidelines): `:focus-visible`, hit-target floors, mobile 16 px inputs without zoom lock, `overscroll-behavior: contain`, URL state, `color-scheme: dark` + Windows `<select>`, and list virtualization thresholds.
- **`Leonxlnx/taste-skill`** — MIT License, Copyright (c) 2026 Leonxlnx (https://github.com/Leonxlnx/taste-skill): multi-width browser finish gate (320 / 390 / 768 / 1024 / 1440 px) checking overflow, collision, and tap size.

## Modifications in agenKic-hub

- Combined the five `aiforui.dev/polish` steps (`break-ui`, `fix-layout-shift`, `mobile-native`, `review-animations`, `emil-design-eng`) into a single ordered browser QA loop with a screenshot-every-state finish gate.
- Extended worst-case data, layout-shift, and motion checks for dense operational dashboards, fleet consoles, and HUDs (`tabular-nums` + `ch` width reservation, middle truncation for IDs, anti-flicker spinner timings, redundant status cues, and stale/disconnected telemetry states).

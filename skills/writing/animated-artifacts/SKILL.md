---
name: animated-artifacts
description: "Build an animated scenario player as a claude.ai Artifact: tabs of cases, one shared clock with Play, Pause, Restart, a scrubber and 1x/2x/4x speed, and one to three SVG stage diagrams per case where actors move along tracks, zones change colour with their holder, badges pop up, an event log lights up line by line and a verdict closes each stage. Use it to compare behaviour side by side: main today against a fix, option 1 against option 2, the happy path against a race. Triggers: 'animated artifact', 'animate the mutex', 'animate this flow', 'scenario player', 'show it moving', 'visualize with animations', '/animated-artifacts'. Not for a static diagram (use visual-explainer). To turn the animation into a video file, use animation-video: it renders frame by frame, never a screen recording."
---

# animated-artifacts

Build a page that plays a scenario, so a reader sees the order of events and can scrub back and forth. The page is one HTML file: a data block that you write, and an engine that you copy unchanged.

The skill includes a worked example in `assets/scenario-player.html`. It models two worker queues sharing a mutex slot pool across four cases.

## When to use it

- A rule decides who goes first, who waits, or who holds what, and the reader must see it over time.
- Two or more versions of the behaviour need a side-by-side look on one clock: today against a fix, or options for a ruling.
- You want to show a race or an ordering bug in motion instead of describing it in prose.

Do not use it for a static structure. A diagram that does not change over time belongs in `visual-explainer`.

## Steps

1. Read the code or the logs first. Every event in the log must come from the code, a run, or a ruling. Write down the source of each step.
2. Call the Artifact tool with `action: "quickstart"` and `intent: "other"`, as its rules ask. Build a plain page, not a typed template.
3. Copy `assets/scenario-player.html` to your work folder. Keep the CSS and the engine. Replace only the text between `/* === DATA START` and `/* === DATA END === */`, the header text, the legend, and the table below the stages.
4. Write the data using the schema below. Sketch each scene on a grid first: track points, zones, stations. Keep labels clear of tracks and of each other.
5. Check the page with `node`:
   ```bash
   node "<skill-dir>/assets/check-harness.cjs" <page.html>
   ```
   The harness clicks each tab and scrubs each view end to end in a stub DOM. It catches script errors, not layout faults.
6. Publish with the Artifact tool. Give one generic `icon` and a one-sentence `description`. To update, publish the same file path again, so the URL stays.
7. Tell the user the link and one line on what each tab shows.

## Data schema

All times are seconds on the shared clock. `END = 9999` means "to the end of the view".

**Scene** (shared by stages that draw the same place):

| Field | Meaning |
|---|---|
| `w`, `h` | SVG viewBox size. 1000 wide works. The SVG scrolls sideways below 640 px. |
| `tracks` | SVG path strings drawn as thick grey lines. |
| `stubs` | Dashed path strings for planned or off-page parts. |
| `zones` | `{id, x, y, w, h, label}`. A rect that takes the colour and the letter of its holder. The label sits to its right. |
| `stations` | `{p:[x,y], label, lx, ly, anchor, big, sub, sy}`. A circle with a label offset by `lx`, `ly`. |
| `decisions` | Optional list of `{p, label, ly}`. Each is a diamond, labelled `ly` below its centre (52 by default, negative for above). `decision` with one object still works. |
| `notes` | `{x, y, text, anchor}`. Small grey text. |

**Stage** (one diagram):

| Field | Meaning |
|---|---|
| `tag` | `[kind, text]`. Kind is `main` (today), `pick` (chosen or built), `alt` (option or unbuilt) or `open` (still to decide). |
| `title` | One sentence that states what happens. |
| `scene` | The scene object. |
| `actors` | `{id, k}`. `id` is one capital letter. Its colour is `--v<id>` and `--v<id>-soft` in the CSS, in light and dark. `k` is keyframes `[[t, x, y], ...]`. Build them with `route(points, t0, speed)`, `then(k, points, t0)` and `stay(point)`. |
| `holds` | `[zoneId, actorId, from, to]`. Who holds a zone, and when. |
| `badges` | `[actorId, from, to, text, kind]`. A pill above the actor. Kind `ok`, `wait` or `bad` adds `PASS`, `WAIT` or `FAIL`. |
| `hazards` | `[from, to, text]`. A red bar at the foot of the stage. |
| `log` | `[t, text, kind]`. A line that lights up at `t`. Start the text with the actor letter to colour it. |
| `verdict` | `[kind, title, text]`. Kind `ok`, `bad`, `warn` or `info`. |

**View** (one tab): `{key, sub, title, text, rules, dur, stages, open}`. `stages` is a list of functions that return a stage. `rules` are chips, such as requirement ids or `file:line`. `open: true` gives the tab a dashed edge.

## Rules for the content

- State at the top that the page is a drawing, not a recording. Name each number that comes from a measurement, and its source.
- One letter and one colour per actor across the whole page. Keep the letters short and explain them in the legend.
- Put today first and the option or fix under it, so a reader compares top to bottom.
- An unbuilt option carries tag `alt` and says "not built" in its tag text.
- Keep each log line one short sentence in STE. The verdict says what the reader should take from the stage.
- Leave the requirement or code table under the stages, so each case links to its source.
- Respect reduced motion. The engine jumps straight to the end state when the viewer prefers reduced motion.

## Engine notes

- `draw(t)` depends on `t` only, so the scrubber can jump to any time.
- A badge follows its actor and stays inside the SVG.
- To add a colour, add `--vX` and `--vX-soft` in all three theme blocks: light, `prefers-color-scheme: dark`, and `data-theme="dark"`.
- The engine has no library. It loads only Google Fonts.

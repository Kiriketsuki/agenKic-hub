---
name: animation-video
description: "Render an animation straight to an mp4, frame by frame, from a purpose-built page with a deterministic clock (window.TOTAL and window.setTime(t)). Playwright steps the clock and pipes each frame to ffmpeg. The video has no browser UI, no scroll and no timing jitter. Use it when the user wants a video of an animation, a walkthrough video of a scenario, or a video to post with a handover. Triggers: 'render it to a video', 'make a video of the animation', 'like the mutex video', 'video instead of screen recording', '/animation-video'. Never screen-record an artifact for this. For an interactive player page use animated-artifacts. This skill covers deterministic HTML or SVG scenes, not narrated or talking-head video editing."
---

# animation-video

Render an animation to an mp4 by drawing each frame deterministically. Do not screen-record a page.

A screen recording of an interactive artifact carries player controls, scrollbars, and browser chrome. Its timing drifts with the browser clock. A frame-by-frame render removes those controls and produces repeatable output.

Start from `assets/scene-template.html`. It implements the deterministic clock contract (`window.TOTAL` and `window.setTime(t)`) with no remote dependencies.

## The page contract

Build one HTML page for the video only. It is not the artifact page.

- The viewport is fixed, 1280x720 by default, with `overflow: hidden`. Draw everything in one SVG of that size.
- It sets `window.TOTAL`, the length in seconds.
- It sets `window.setTime(t)`, which draws the exact state at time `t` and reads nothing else.
- It has no controls, buttons, scrollbars, tabs or hover states.
- It is deterministic. Do not use `Date.now`, timers, `requestAnimationFrame`, CSS transitions or CSS animations. The same `t` gives the same pixels every time.
- It loads no remote assets. Fonts are local, or system fonts with a fallback.
- It holds its data in a `.js` file that sets a global, for example `window.TRACE = {...}`, loaded with a `<script>` tag. The page opens from disk with no server, so `fetch` of a JSON file fails.

`assets/scene-template.html` is a minimal page that keeps this contract. Copy the template and replace its data and drawing.

## Steps

1. **Find the real data.** Every position, leg, wait, and release comes from code, a trace, or a log. Write down the source of each event. If an existing animated artifact shows the same scenario, reuse its data block and geometry without the player controls. Write a build script that reads the source and emits the `.js` data file. That way the script computes every number for rebuilds.
2. **Plan the sections.** Give each section a start time, an end time, a title, and one caption. A typical order is a title card, the scenarios, a summary, and an end card. Hold a key state long enough to read it, about 3 to 5 seconds.
   A long trace does not fit a short video at 1x. Map video time to trace time in pieces: play rate, step holds, and marked skips over empty gaps. Show the trace clock and the play speed on screen, so the viewer can tell video time from trace time.
3. **Build the page** from the template, in a work folder. Keep labels clear of tracks and of each other at 1280x720.
4. **Check stills.** Render 8 to 10 key times and inspect each PNG yourself:
   ```bash
   node <skill-dir>/scripts/capture.mjs check page.html check/ 0,5,12.5,30
   ```
   Fix any overlap, clipping, unreadable text, or misplaced event. Then check again.
5. **Render the video:**
   ```bash
   node <skill-dir>/scripts/capture.mjs video page.html out.mp4 --fps 20
   ```
   Every run ends with one `RESULT capture OK` or `RESULT capture FAIL: <reason>` line. A page error, a missing `TOTAL` or `setTime`, or a non-zero `ffmpeg` exit prints FAIL.
6. **Verify the mp4.** Check the video file on its own, without the page:
   - Run `ffprobe -v error -show_entries format=duration:stream=width,height,r_frame_rate,codec_name -of compact out.mp4`. Expect `h264` at the planned size, rate, and duration.
   - Extract sample frames, for example `ffmpeg -ss 30 -i out.mp4 -frames:v 1 f30.png`, and inspect them visually.
7. **Report** the mp4 path, its duration, size, and resolution, the section times, and the source of the data. Post or publish it only when the user asks.

## The capture script

Make sure `node`, `playwright`, and `ffmpeg` are on `PATH`, or pass the environment overrides below.

`scripts/capture.mjs` loads the page in Playwright Chromium. It waits for fonts, steps `setTime(i / fps)` for each frame, captures a JPEG screenshot, and pipes it into `ffmpeg` (`libx264`, `crf 20`, `yuv420p`, `faststart`).

| Option | Default | Use |
|---|---|---|
| `--fps` | 20 | 20 works for moving actors. Use 30 for fast motion |
| `--width`, `--height` | 1280, 720 | Must match the SVG size of the page |
| `--crf` | 20 | Lower gives higher quality and a larger file |
| `PLAYWRIGHT_ROOT` env | local package resolution | Folder or `package.json` where `playwright` lives |
| `CHROMIUM_BIN` env | `chromium` on PATH or Playwright browser | Override the Chromium binary path (`CHROMIUM_PATH` also works) |
| `FFMPEG_BIN` env | `ffmpeg` on PATH | Override the `ffmpeg` binary path |

A render takes about 1 second of wall time per 2 to 4 frames. A 2-minute video at 20 fps (2,400 frames) takes about 10 to 20 minutes.

## Rules

- Never screen-record an artifact or a live app for an animation video. A recording of real software in use is a different task.
- Do not invent motion. If the data misses a step, say so in a caption or drop the step and tell the user.
- Captions follow the STE rules: short sentences, no em dash, no semicolon.
- Keep the work folder with the page, the stills, and the render command so you can rebuild the video.

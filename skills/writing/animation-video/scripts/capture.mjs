// Renders a setTime page to stills or to an mp4, frame by frame.
//
// Usage:
//   node capture.mjs check <page.html> <outDir> t1,t2,...   writes <outDir>/frame-<t>.png
//   node capture.mjs video <page.html> <out.mp4> [--fps 20] [--width 1280] [--height 720] [--crf 20]
//
// The page must set window.TOTAL (seconds) and window.setTime(t), which draws the
// exact state at time t with no reference to the wall clock.
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { accessSync, constants as fsConstants, mkdirSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

function loadPlaywright() {
  const root = process.env.PLAYWRIGHT_ROOT;
  if (root) {
    const resolved = path.resolve(root);
    const anchor = resolved.endsWith(".json")
      ? resolved
      : path.join(resolved, "package.json");
    return createRequire(anchor)("playwright");
  }
  try {
    return createRequire(import.meta.url)("playwright");
  } catch {
    try {
      return createRequire(path.join(process.cwd(), "package.json"))("playwright");
    } catch {
      throw new Error(
        "Cannot find \"playwright\". Install it or set PLAYWRIGHT_ROOT to a project directory with node_modules/playwright."
      );
    }
  }
}

function findOnPath(names) {
  const dirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  for (const dir of dirs) {
    for (const name of names) {
      const candidate = path.join(dir, name);
      try {
        accessSync(candidate, fsConstants.X_OK);
        return candidate;
      } catch {}
    }
  }
  return undefined;
}

const [mode, pageArg, outArg, ...rest] = process.argv.slice(2);
if (!["check", "video"].includes(mode) || !pageArg || !outArg) {
  console.error("usage: capture.mjs check <page.html> <outDir> t1,t2,... | video <page.html> <out.mp4> [--fps N] [--width W] [--height H] [--crf N]");
  process.exit(2);
}

const opt = (name, def, integer = false) => {
  const flag = `--${name}`;
  const eq = rest.find((arg) => arg.startsWith(`${flag}=`));
  let raw;
  if (eq !== undefined) {
    raw = eq.slice(flag.length + 1);
  } else {
    const i = rest.indexOf(flag);
    if (i < 0) return def;
    if (i + 1 >= rest.length) {
      console.error(`RESULT capture FAIL: missing value for ${flag}`);
      process.exit(2);
    }
    raw = rest[i + 1];
  }
  const val = raw.trim() === "" ? NaN : Number(raw);
  if (!Number.isFinite(val) || val <= 0 || (integer && !Number.isInteger(val))) {
    const kind = integer ? "positive integer" : "positive number";
    console.error(`RESULT capture FAIL: ${flag} must be a ${kind}, got "${raw}"`);
    process.exit(2);
  }
  return val;
};

const FPS = opt("fps", 20);
const W = opt("width", 1280, true);
const H = opt("height", 720, true);
const CRF = opt("crf", 20);
const CHROMIUM_BIN = process.env.CHROMIUM_BIN
  || process.env.CHROMIUM_PATH
  || findOnPath(["chromium", "chromium-browser", "google-chrome"]);
const FFMPEG_BIN = process.env.FFMPEG_BIN || "ffmpeg";

// Every failure ends with one RESULT line, so a caller can grep for it.
async function main() {
  const { chromium } = loadPlaywright();
  const launchOpts = { args: ["--no-sandbox", "--disable-gpu"] };
  if (CHROMIUM_BIN) launchOpts.executablePath = CHROMIUM_BIN;
  const browser = await chromium.launch(launchOpts);
  let pageErrors = 0;
  try {
    const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
    page.on("pageerror", (e) => { pageErrors += 1; console.error("PAGE ERROR", e.message); });
    await page.goto(pathToFileURL(path.resolve(pageArg)).href);
    await page.evaluate(() => document.fonts.ready);
    const total = await page.evaluate(() => window.TOTAL);
    const hasSetTime = await page.evaluate(() => typeof window.setTime === "function");
    if (!(total > 0) || !hasSetTime) {
      throw new Error(`page must define window.TOTAL > 0 and window.setTime(t). TOTAL=${total} setTime=${hasSetTime}`);
    }
    console.log("total seconds", total);

    if (mode === "check") {
      const times = (rest[0] || "").split(",").filter(Boolean).map(Number);
      if (times.length === 0 || times.some((t) => !Number.isFinite(t) || t < 0)) {
        throw new Error("check mode needs a list of non-negative times, for example 0,5.5,30");
      }
      mkdirSync(outArg, { recursive: true });
      for (const t of times) {
        await page.evaluate((x) => window.setTime(x), t);
        await page.screenshot({ path: path.join(outArg, `frame-${t}.png`) });
      }
      console.log("wrote", times.length, "stills to", outArg);
    } else {
      const ff = spawn(FFMPEG_BIN, [
        "-y", "-loglevel", "error",
        "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "mjpeg", "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", String(CRF),
        "-pix_fmt", "yuv420p", "-r", String(FPS), "-movflags", "+faststart", outArg,
      ], { stdio: ["pipe", "inherit", "inherit"] });
      const done = new Promise((res, rej) => {
        ff.on("error", rej);
        ff.stdin.on("error", (err) => {
          if (err.code !== "EPIPE") rej(err);
        });
        ff.on("close", (c) => (c === 0 ? res() : rej(new Error(`ffmpeg exited ${c}`))));
      });
      const frames = Math.round(total * FPS);
      for (let i = 0; i < frames; i++) {
        await page.evaluate((x) => window.setTime(x), i / FPS);
        const buf = await page.screenshot({ type: "jpeg", quality: 93 });
        if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once("drain", r));
        if (i % (FPS * 10) === 0) console.log(`frame ${i} of ${frames}`);
      }
      ff.stdin.end();
      await done;
      console.log("wrote", outArg, frames, "frames at", FPS, "fps");
    }
  } finally {
    await browser.close();
  }
  return pageErrors;
}

main().then((pageErrors) => {
  if (pageErrors > 0) {
    console.error(`RESULT capture FAIL: ${pageErrors} page errors`);
    process.exit(1);
  }
  console.log("RESULT capture OK");
}, (e) => {
  console.error(`RESULT capture FAIL: ${e.message}`);
  process.exit(1);
});

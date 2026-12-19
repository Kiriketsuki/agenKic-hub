#!/usr/bin/env node
/**
 * kisometric CLI: lint, render, contact-sheet, and showcase isometric technical SVGs.
 * Zero external runtime dependencies (Node 20+ built-ins + iso-kernel.mjs).
 */

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { detectIntersections, oklabLuminance } from './iso-kernel.mjs';

const COS30 = Math.sqrt(3) / 2;

// ---------------------------------------------------------------------------
// Argument parsing & source loading
// ---------------------------------------------------------------------------

function parseArgs(argv) {
  const [cmd, ...rest] = argv;
  const positional = [];
  const flags = {};
  for (let i = 0; i < rest.length; i++) {
    const arg = rest[i];
    if (arg.startsWith('--')) {
      const key = arg.slice(2);
      const next = rest[i + 1];
      if (!next || next.startsWith('--')) {
        flags[key] = true;
      } else {
        flags[key] = next;
        i += 1;
      }
    } else if (arg === '-o') {
      flags.out = rest[++i];
    } else {
      positional.push(arg);
    }
  }
  return { cmd, positional, flags };
}

async function loadInput(inputPath, state = {}) {
  const abs = path.resolve(inputPath);
  if (!fs.existsSync(abs)) {
    throw new Error(`Input file not found: ${abs}`);
  }
  if (abs.endsWith('.mjs') || abs.endsWith('.js')) {
    const mod = await import(`${pathToFileURL(abs).href}?t=${Date.now()}`);
    if (typeof mod.render !== 'function') {
      throw new Error(`Scene module ${abs} must export render(state)`);
    }
    const svg = mod.render(state);
    const meta = typeof mod.meta === 'function' ? mod.meta(state) : null;
    return { svg, meta, isModule: true, mod, abs };
  }
  const svg = fs.readFileSync(abs, 'utf8');
  return { svg, meta: null, isModule: false, mod: null, abs };
}

// ---------------------------------------------------------------------------
// XML attribute & CSS helpers
// ---------------------------------------------------------------------------

function parseAttrs(attrStr) {
  const attrs = {};
  const re = /([a-zA-Z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
  let m;
  while ((m = re.exec(attrStr)) !== null) {
    attrs[m[1]] = m[2] ?? m[3] ?? '';
  }
  return attrs;
}

function parseStyleProps(styleStr = '') {
  const props = {};
  for (const decl of styleStr.split(';')) {
    const idx = decl.indexOf(':');
    if (idx === -1) continue;
    props[decl.slice(0, idx).trim().toLowerCase()] = decl.slice(idx + 1).trim();
  }
  return props;
}

/** Remove top-level `@supports ... { ... }` blocks while keeping balanced inner braces intact. */
function stripSupportsBlocks(css) {
  let out = '';
  let i = 0;
  while (i < css.length) {
    const idx = css.indexOf('@supports', i);
    if (idx === -1) {
      out += css.slice(i);
      break;
    }
    out += css.slice(i, idx);
    const brace = css.indexOf('{', idx);
    if (brace === -1) break;
    let depth = 1;
    let j = brace + 1;
    while (j < css.length && depth > 0) {
      if (css[j] === '{') depth += 1;
      else if (css[j] === '}') depth -= 1;
      j += 1;
    }
    i = j;
  }
  return out;
}

function extractCssRuleHex(css, exactSelector) {
  const re = /([^{}]+)\{([^{}]*)\}/g;
  let hex = null;
  let m;
  while ((m = re.exec(css)) !== null) {
    const selectors = m[1]
      .split(',')
      .map((s) => s.trim().replace(/\s+/g, ' '));
    if (selectors.includes(exactSelector)) {
      const fillMatch = m[2].match(/fill\s*:\s*(#[0-9a-fA-F]{3,6})\b/i);
      if (fillMatch) hex = fillMatch[1];
    }
  }
  return hex;
}

const extractCssRoleHex = (css, roleClass) => extractCssRuleHex(css, `.${roleClass}`);

function extractBaseFontSize(css) {
  const m = css.match(/font\s*:\s*(?:[a-z]+\s+)?(\d+(?:\.\d+)?)px/i) || css.match(/font-size\s*:\s*(\d+(?:\.\d+)?)px/i);
  return m ? Number(m[1]) : 11;
}

// ---------------------------------------------------------------------------
// SVG path & transform parsers for bounds & overlap lint
// ---------------------------------------------------------------------------

function tokenizePath(d) {
  return d.match(/[a-zA-Z]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?/g) || [];
}

/** Walk an SVG path string and invoke `onPt(x, y)` for every vertex/endpoint. */
function collectPathPoints(d, onPt) {
  const tokens = tokenizePath(d);
  let i = 0;
  let cmd = '';
  let cx = 0;
  let cy = 0;
  let sx = 0;
  let sy = 0;

  const isCmd = (tok) => /^[a-zA-Z]$/.test(tok);
  const num = () => parseFloat(tokens[i++]);

  while (i < tokens.length) {
    if (isCmd(tokens[i])) {
      cmd = tokens[i++];
      if (cmd === 'Z' || cmd === 'z') {
        cx = sx;
        cy = sy;
        continue;
      }
    }
    const rel = cmd === cmd.toLowerCase();
    const C = cmd.toUpperCase();

    if (C === 'M' || C === 'L' || C === 'T') {
      while (i + 1 < tokens.length && !isCmd(tokens[i])) {
        const nx = num() + (rel ? cx : 0);
        const ny = num() + (rel ? cy : 0);
        cx = nx;
        cy = ny;
        if (C === 'M') {
          sx = cx;
          sy = cy;
          cmd = rel ? 'l' : 'L';
        }
        onPt(cx, cy);
      }
    } else if (C === 'H') {
      while (i < tokens.length && !isCmd(tokens[i])) {
        cx = num() + (rel ? cx : 0);
        onPt(cx, cy);
      }
    } else if (C === 'V') {
      while (i < tokens.length && !isCmd(tokens[i])) {
        cy = num() + (rel ? cy : 0);
        onPt(cx, cy);
      }
    } else if (C === 'C') {
      while (i + 5 < tokens.length && !isCmd(tokens[i])) {
        const x1 = num() + (rel ? cx : 0);
        const y1 = num() + (rel ? cy : 0);
        const x2 = num() + (rel ? cx : 0);
        const y2 = num() + (rel ? cy : 0);
        const nx = num() + (rel ? cx : 0);
        const ny = num() + (rel ? cy : 0);
        onPt(x1, y1);
        onPt(x2, y2);
        cx = nx;
        cy = ny;
        onPt(cx, cy);
      }
    } else if (C === 'S' || C === 'Q') {
      while (i + 3 < tokens.length && !isCmd(tokens[i])) {
        const x1 = num() + (rel ? cx : 0);
        const y1 = num() + (rel ? cy : 0);
        const nx = num() + (rel ? cx : 0);
        const ny = num() + (rel ? cy : 0);
        onPt(x1, y1);
        cx = nx;
        cy = ny;
        onPt(cx, cy);
      }
    } else if (C === 'A') {
      while (i + 6 < tokens.length && !isCmd(tokens[i])) {
        num(); // rx
        num(); // ry
        num(); // x-axis-rotation
        num(); // large-arc-flag
        num(); // sweep-flag
        const nx = num() + (rel ? cx : 0);
        const ny = num() + (rel ? cy : 0);
        cx = nx;
        cy = ny;
        onPt(cx, cy);
      }
    } else {
      i += 1;
    }
  }
}

function parseTransformTranslation(transform = '') {
  const m = transform.match(/translate\(\s*([^,\s)]+)(?:[\s,]+([^)\s]+))?\s*\)/i);
  if (m) {
    return [parseFloat(m[1]) || 0, parseFloat(m[2] ?? '0') || 0];
  }
  return [0, 0];
}

function decodeXml(str) {
  return str
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'");
}

// ---------------------------------------------------------------------------
// SVG structural, CSS, bounds, and geometric linter
// ---------------------------------------------------------------------------

/** Run static + optional scene-metadata checks and return findings + summary. */
export function lintSvg(svg, { meta = null, strict = false } = {}) {
  const findings = [];
  const add = (rule, severity, message, extra = {}) => {
    const finalSev = strict && severity === 'warning' ? 'error' : severity;
    findings.push({ rule, severity: finalSev, message, ...extra });
  };

  // 1. SVG root structure & viewBox
  const rootMatch = svg.match(/<svg\b([^>]*)>/i);
  if (!rootMatch) {
    add('svg-structure', 'error', 'Missing root <svg> element');
    return buildLintReport(findings);
  }
  const rootAttrs = parseAttrs(rootMatch[1]);
  if (!rootAttrs.xmlns || !rootAttrs.xmlns.includes('www.w3.org/2000/svg')) {
    add('svg-structure', 'error', 'Root <svg> lacks xmlns="http://www.w3.org/2000/svg"');
  }
  const vbNums = (rootAttrs.viewBox || '')
    .trim()
    .split(/[\s,]+/)
    .map(Number);
  if (vbNums.length !== 4 || vbNums.some((n) => !Number.isFinite(n)) || vbNums[2] <= 0 || vbNums[3] <= 0) {
    add('svg-structure', 'error', `Invalid or missing viewBox: "${rootAttrs.viewBox || ''}"`);
    return buildLintReport(findings);
  }
  const [vx, vy, vw, vh] = vbNums;
  const vbMaxX = vx + vw;
  const vbMaxY = vy + vh;

  // 2. Stylesheet portability & lighting luminance order
  const styleBlocks = [...svg.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/gi)].map((m) => m[1]);
  const fullCss = styleBlocks.join('\n');
  const baseCss = stripSupportsBlocks(fullCss);
  const baseFontSize = extractBaseFontSize(fullCss);

  if (/color-mix\s*\(/i.test(baseCss) || /var\(\s*--/i.test(baseCss)) {
    add(
      'portable-css',
      'error',
      'Unwrapped CSS var(--...) or color-mix() in base stylesheet renders black in static SVG engines; resolve static hex defaults and wrap live custom properties inside @supports',
    );
  }

  const checkLightingPair = (labelA, hexA, labelB, hexB, prefix = '') => {
    if (!hexA || !hexB) return;
    const lA = oklabLuminance(hexA);
    const lB = oklabLuminance(hexB);
    if (lA <= lB + 1e-4) {
      add(
        'lighting-order',
        'error',
        `${prefix}Shading order inverted: expected L(${labelA}) > L(${labelB}), got ${hexA} (${lA.toFixed(3)}) vs ${hexB} (${lB.toFixed(3)})`,
      );
    }
  };

  const topHex = extractCssRoleHex(baseCss, 'top');
  const leftHex = extractCssRoleHex(baseCss, 'left');
  const rightHex = extractCssRoleHex(baseCss, 'right');
  checkLightingPair('top', topHex, 'left', leftHex);
  checkLightingPair('left', leftHex, 'right', rightHex);
  checkLightingPair('top', topHex, 'right', rightHex);

  const onTopHex = extractCssRuleHex(baseCss, '.on .top');
  const onLeftHex = extractCssRuleHex(baseCss, '.on .left');
  const onRightHex = extractCssRuleHex(baseCss, '.on .right');
  checkLightingPair('on.top', onTopHex, 'on.left', onLeftHex, 'Accent ');
  checkLightingPair('on.left', onLeftHex, 'on.right', onRightHex, 'Accent ');
  checkLightingPair('on.top', onTopHex, 'on.right', onRightHex, 'Accent ');

  // 3. Broken ID references (clip-path / fill / filter url(#id))
  const ids = new Set([...svg.matchAll(/\bid\s*=\s*(?:"([^"]*)"|'([^']*)')/g)].map((m) => m[1] ?? m[2]));
  for (const m of svg.matchAll(/url\(\s*#([^)\s"']+)\s*\)/g)) {
    if (!ids.has(m[1])) {
      add('broken-ref', 'error', `Missing target id="#${m[1]}" referenced by url(#${m[1]})`);
    }
  }

  // 4. Token scan for transforms, scaled strokes, geometry bounds, and label boxes
  const tagRe = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z][\w:-]*)([^>]*?)(\/?)>/g;
  const skipTags = new Set(['defs', 'clipPath', 'mask', 'symbol', 'pattern']);
  const stack = [{ dx: 0, dy: 0, skip: false, scaled: false }];
  const tol = 1.5;
  const textBoxes = [];
  let textStartPos = null;
  let textStartAttrs = null;

  const checkPt = (tag, x, y) => {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    if (x < vx - tol || x > vbMaxX + tol || y < vy - tol || y > vbMaxY + tol) {
      add(
        'viewbox-bounds',
        'error',
        `<${tag}> vertex (${x.toFixed(1)}, ${y.toFixed(1)}) falls outside viewBox [${vx}, ${vy}, ${vw}, ${vh}]`,
      );
    }
  };

  let tok;
  while ((tok = tagRe.exec(svg)) !== null) {
    if (tok[0].startsWith('<!--')) continue;
    const isClose = tok[1] === '/';
    const tag = tok[2];
    const attrStr = tok[3] || '';
    const selfClose = tok[4] === '/';

    if (tag === 'text') {
      if (!isClose && !selfClose) {
        textStartPos = tok.index + tok[0].length;
        textStartAttrs = parseAttrs(attrStr);
        continue;
      }
      if (isClose && textStartPos !== null) {
        const inner = decodeXml(svg.slice(textStartPos, tok.index).replace(/<[^>]+>/g, '').trim());
        textStartPos = null;
        const parent = stack[stack.length - 1];
        if (!parent.skip && inner) {
          const tAttrs = textStartAttrs;
          const styleProps = parseStyleProps(tAttrs.style || '');
          const fontSize = parseFloat(tAttrs['font-size'] || styleProps['font-size'] || baseFontSize) || baseFontSize;
          const [lx, ly] = parseTransformTranslation(tAttrs.transform || '');
          const hasMatrix = /matrix\(/i.test(tAttrs.transform || '');
          const rotMatch = (tAttrs.transform || '').match(/rotate\(\s*([^,\s)]+)/i);
          const x = (parseFloat(tAttrs.x || '0') || 0) + parent.dx + lx;
          const y = (parseFloat(tAttrs.y || '0') || 0) + parent.dy + ly;
          const anchor = (tAttrs['text-anchor'] || styleProps['text-anchor'] || 'start').toLowerCase();
          if (!hasMatrix) {
            const estW = Math.max(fontSize * 0.6, inner.length * fontSize * 0.58);
            let xMin = anchor === 'end' ? x - estW : anchor === 'middle' ? x - estW / 2 : x;
            let xMax = xMin + estW;
            let yMin = y - fontSize * 0.85;
            let yMax = y + fontSize * 0.25;
            if (rotMatch) {
              const rad = (parseFloat(rotMatch[1]) * Math.PI) / 180;
              const c = Math.cos(rad);
              const s = Math.sin(rad);
              const hw = estW / 2;
              const hh = fontSize * 0.6;
              const rxSpan = Math.abs(hw * c) + Math.abs(hh * s);
              const rySpan = Math.abs(hw * s) + Math.abs(hh * c);
              xMin = x - rxSpan;
              xMax = x + rxSpan;
              yMin = y - rySpan;
              yMax = y + rySpan;
            }
            if (xMin < vx - tol || xMax > vbMaxX + tol || yMin < vy - tol || yMax > vbMaxY + tol) {
              add(
                'viewbox-bounds',
                'error',
                `<text> "${inner}" box [${xMin.toFixed(1)}..${xMax.toFixed(1)}, ${yMin.toFixed(1)}..${yMax.toFixed(1)}] clips viewBox [${vx}, ${vy}, ${vw}, ${vh}]`,
              );
            }
            textBoxes.push({ text: inner, x, y, xMin, xMax, yMin, yMax, anchor, fontSize });
          }
        }
        continue;
      }
    }
    if (textStartPos !== null) {
      continue;
    }

    const parent = stack[stack.length - 1];
    if (isClose) {
      if (stack.length > 1) stack.pop();
      continue;
    }

    const attrs = parseAttrs(attrStr);
    const [tx, ty] = parseTransformTranslation(attrs.transform || '');
    const hasScale = /\bscale\s*\(/i.test(attrs.transform || '');
    const nextCtx = {
      dx: parent.dx + tx,
      dy: parent.dy + ty,
      skip: parent.skip || skipTags.has(tag),
      scaled: parent.scaled || hasScale,
    };

    if (!nextCtx.skip) {
      if (nextCtx.scaled && ['path', 'rect', 'circle', 'ellipse', 'line', 'polygon', 'polyline'].includes(tag)) {
        const ve = attrs['vector-effect'] || parseStyleProps(attrs.style || '')['vector-effect'];
        const cls = attrs.class || '';
        const noStrokeClass = /^(left|right|arrow|callout-|dim-|light-)/.test(cls);
        if (!noStrokeClass && ve !== 'non-scaling-stroke') {
          add(
            'scaled-stroke',
            'error',
            `<${tag}> sits inside a transform scale() without vector-effect="non-scaling-stroke"`,
          );
        }
      }

      if (tag === 'path' && attrs.d) {
        collectPathPoints(attrs.d, (x, y) => checkPt('path', x + nextCtx.dx, y + nextCtx.dy));
      } else if (tag === 'line') {
        checkPt('line', (parseFloat(attrs.x1 || 0) || 0) + nextCtx.dx, (parseFloat(attrs.y1 || 0) || 0) + nextCtx.dy);
        checkPt('line', (parseFloat(attrs.x2 || 0) || 0) + nextCtx.dx, (parseFloat(attrs.y2 || 0) || 0) + nextCtx.dy);
      } else if (tag === 'rect') {
        const x = (parseFloat(attrs.x || 0) || 0) + nextCtx.dx;
        const y = (parseFloat(attrs.y || 0) || 0) + nextCtx.dy;
        const w = parseFloat(attrs.width || 0) || 0;
        const h = parseFloat(attrs.height || 0) || 0;
        checkPt('rect', x, y);
        checkPt('rect', x + w, y + h);
      } else if (tag === 'circle') {
        const cx = (parseFloat(attrs.cx || 0) || 0) + nextCtx.dx;
        const cy = (parseFloat(attrs.cy || 0) || 0) + nextCtx.dy;
        const r = parseFloat(attrs.r || 0) || 0;
        checkPt('circle', cx - r, cy - r);
        checkPt('circle', cx + r, cy + r);
      } else if (tag === 'polygon' || tag === 'polyline') {
        const nums = (attrs.points || '').trim().split(/[\s,]+/).map(Number);
        for (let k = 0; k + 1 < nums.length; k += 2) {
          checkPt(tag, nums[k] + nextCtx.dx, nums[k + 1] + nextCtx.dy);
        }
      }
    }

    if (!selfClose && tag !== 'path' && tag !== 'line' && tag !== 'rect' && tag !== 'circle' && tag !== 'ellipse' && tag !== 'polygon' && tag !== 'polyline') {
      stack.push(nextCtx);
    }
  }

  // 5. Pairwise <text> bounding-box overlap check
  // Group vertically paired name/value callouts sharing x and anchor into one logical block.
  const blocks = [];
  for (const tb of textBoxes) {
    const match = blocks.find(
      (b) =>
        b.anchor === tb.anchor &&
        Math.abs(b.x - tb.x) < 2 &&
        tb.y > b.yMax &&
        tb.y - b.yMax < tb.fontSize * 1.9,
    );
    if (match) {
      match.xMin = Math.min(match.xMin, tb.xMin);
      match.xMax = Math.max(match.xMax, tb.xMax);
      match.yMin = Math.min(match.yMin, tb.yMin);
      match.yMax = Math.max(match.yMax, tb.yMax);
      match.texts.push(tb.text);
    } else {
      blocks.push({
        x: tb.x,
        anchor: tb.anchor,
        xMin: tb.xMin,
        xMax: tb.xMax,
        yMin: tb.yMin,
        yMax: tb.yMax,
        texts: [tb.text],
      });
    }
  }
  for (let i = 0; i < blocks.length; i++) {
    for (let j = i + 1; j < blocks.length; j++) {
      const a = blocks[i];
      const b = blocks[j];
      const ox = Math.min(a.xMax, b.xMax) - Math.max(a.xMin, b.xMin);
      const oy = Math.min(a.yMax, b.yMax) - Math.max(a.yMin, b.yMin);
      if (ox > 1.0 && oy > 1.0) {
        add(
          'label-overlap',
          'error',
          `Label "${a.texts.join(' / ')}" overlaps "${b.texts.join(' / ')}" by ${ox.toFixed(1)}x${oy.toFixed(1)}px`,
        );
      }
    }
  }

  // 6. Scene metadata geometry checks (min feature readability & 3D solid intersection)
  if (meta && Array.isArray(meta.boxes)) {
    const scale = meta.scale;
    if (Number.isFinite(scale) && scale > 0) {
      for (const box of meta.boxes) {
        const minSide = Math.min(box.w, box.d, box.h);
        const minPx = minSide * COS30 * scale;
        if (minPx < 4) {
          add(
            'min-part-size',
            'warning',
            `Box "${box.id || 'unnamed'}" shortest projected extent is ${minPx.toFixed(1)}px (< 4px readable threshold)`,
          );
        }
      }
    }
    const solidBoxes = meta.boxes.filter((b) => !b.allowIntersection);
    for (const hit of detectIntersections(solidBoxes)) {
      add(
        'box-intersection',
        'warning',
        `3D boxes intersect: "${hit.a.id || hit.i}" and "${hit.b.id || hit.j}"`,
      );
    }
  }

  return buildLintReport(findings);
}

function buildLintReport(findings) {
  // Deduplicate repeated boundary messages per rule+text while keeping exact counts accurate.
  const seen = new Set();
  const deduped = [];
  for (const f of findings) {
    const key = `${f.rule}|${f.severity}|${f.message}`;
    if (!seen.has(key)) {
      seen.add(key);
      deduped.push(f);
    }
  }
  const errors = deduped.filter((f) => f.severity === 'error').length;
  const warnings = deduped.filter((f) => f.severity === 'warning').length;
  return { ok: errors === 0, errors, warnings, findings: deduped };
}

// ---------------------------------------------------------------------------
// Rasterizer discovery & PNG rendering
// ---------------------------------------------------------------------------

function commandExists(name) {
  try {
    execFileSync(process.platform === 'win32' ? 'where' : 'which', [name], { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

export function detectRenderer(preferred = null) {
  const candidates = preferred ? [preferred] : ['resvg', 'rsvg-convert', 'chromium', 'google-chrome', 'chrome'];
  for (const cmd of candidates) {
    if (commandExists(cmd)) return cmd;
  }
  return null;
}

function injectBackground(svg, bg) {
  if (!bg) return svg;
  const vbMatch = svg.match(/viewBox\s*=\s*["']([^"']+)["']/i);
  const [vx = 0, vy = 0, vw = 800, vh = 600] = (vbMatch?.[1] || '').trim().split(/[\s,]+/).map(Number);
  return svg.replace(
    /(<svg\b[^>]*>)/i,
    `$1<rect x="${vx}" y="${vy}" width="${vw}" height="${vh}" fill="${bg}"/>`,
  );
}

function parseSvgSize(svg) {
  const root = svg.match(/<svg\b([^>]*)>/i);
  const attrs = root ? parseAttrs(root[1]) : {};
  const [, , vbw, vbh] = (attrs.viewBox || '0 0 600 400').trim().split(/[\s,]+/).map(Number);
  return {
    width: Math.ceil(parseFloat(attrs.width) || vbw || 600),
    height: Math.ceil(parseFloat(attrs.height) || vbh || 400),
    viewBox: (attrs.viewBox || `0 0 ${vbw || 600} ${vbh || 400}`).trim().split(/[\s,]+/).map(Number),
  };
}

function resolveSystemFonts() {
  const query = (generic, fallback) => {
    try {
      const out = execFileSync('fc-match', ['-f', '%{family[0]}', generic], {
        encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'ignore'],
      }).trim();
      return out || fallback;
    } catch {
      return fallback;
    }
  };
  return {
    sans: query('sans-serif', 'Liberation Sans'),
    mono: query('monospace', 'Liberation Mono'),
  };
}

/** Rasterize an SVG string to a PNG file using resvg, rsvg-convert, or headless Chromium. */
export function renderSvgToPng(svg, outPath, { scale = 2, bg = null, renderer = null } = {}) {
  const bin = detectRenderer(renderer);
  if (!bin) {
    throw new Error('No SVG renderer found. Install resvg, rsvg-convert, or chromium.');
  }
  const absOut = path.resolve(outPath);
  fs.mkdirSync(path.dirname(absOut), { recursive: true });

  const prepared = injectBackground(svg, bg);
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'kisometric-'));
  const tmpSvg = path.join(tmpDir, 'frame.svg');
  fs.writeFileSync(tmpSvg, prepared, 'utf8');

  const { width, height } = parseSvgSize(prepared);
  const zoom = Math.max(1, Number(scale) || 1);

  try {
    if (bin === 'resvg') {
      const fonts = resolveSystemFonts();
      execFileSync(
        bin,
        [
          '--font-family',
          fonts.sans,
          '--sans-serif-family',
          fonts.sans,
          '--monospace-family',
          fonts.mono,
          '--zoom',
          String(zoom),
          tmpSvg,
          absOut,
        ],
        { stdio: 'pipe' },
      );
    } else if (bin === 'rsvg-convert') {
      execFileSync(bin, ['-z', String(zoom), '-f', 'png', '-o', absOut, tmpSvg], { stdio: 'pipe' });
    } else {
      const chromeArgs = [
        '--headless=new',
        '--disable-gpu',
        '--hide-scrollbars',
        `--force-device-scale-factor=${zoom}`,
        `--window-size=${Math.ceil(width)},${Math.ceil(height)}`,
        `--screenshot=${absOut}`,
        pathToFileURL(tmpSvg).href,
      ];
      try {
        execFileSync(bin, chromeArgs, { stdio: 'pipe' });
      } catch (err) {
        const stderrText = String(err?.stderr || err?.message || '');
        if (/No usable sandbox|zygote_host_impl_linux/i.test(stderrText)) {
          execFileSync(bin, ['--no-sandbox', ...chromeArgs], { stdio: 'pipe' });
        } else {
          throw err;
        }
      }
    }
    return { path: absOut, renderer: bin, width: Math.ceil(width * zoom), height: Math.ceil(height * zoom) };
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

// ---------------------------------------------------------------------------
// Diagnostic contact sheet generator (light, dark, zoom, multi-state)
// ---------------------------------------------------------------------------

function makeCropSvg(svg, zoomBox = null) {
  const { viewBox } = parseSvgSize(svg);
  const [vx, vy, vw, vh] = viewBox;
  const crop = zoomBox
    ? zoomBox
    : [vx + vw * 0.22, vy + vh * 0.26, vw * 0.56, vh * 0.56];
  return svg
    .replace(/viewBox\s*=\s*["'][^"']*["']/i, `viewBox="${crop.map((n) => n.toFixed(2)).join(' ')}"`)
    .replace(/\bwidth\s*=\s*["'][^"']*["']/i, `width="${Math.round(vw)}"`)
    .replace(/\bheight\s*=\s*["'][^"']*["']/i, `height="${Math.round(vh)}"`);
}

function pngDataUri(svg, opts) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'kisometric-tile-'));
  const outPng = path.join(tmpDir, 'tile.png');
  try {
    const info = renderSvgToPng(svg, outPng, opts);
    const b64 = fs.readFileSync(outPng).toString('base64');
    return { uri: `data:image/png;base64,${b64}`, renderer: info.renderer };
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

function buildContactSheet(loaded, { states = null, zoom = null, renderer = null } = {}) {
  const tiles = [];

  if (loaded.isModule) {
    const lightSvg = loaded.mod.render({ theme: 'light' });
    const darkSvg = loaded.mod.render({ theme: 'dark' });
    const zoomSvg = makeCropSvg(lightSvg, zoom);
    tiles.push({ label: 'Light (1x)', svg: lightSvg, bg: '#ffffff', cardBg: '#ffffff', ink: '#171717', border: '#d4d4d8' });
    tiles.push({ label: 'Dark (1x)', svg: darkSvg, bg: '#14161a', cardBg: '#14161a', ink: '#f3f4f6', border: '#2d323b' });
    tiles.push({ label: 'Detail Crop (2x)', svg: zoomSvg, bg: '#ffffff', cardBg: '#ffffff', ink: '#171717', border: '#d4d4d8' });

    if (states && states.length) {
      for (const st of states) {
        const tag = st.label || JSON.stringify(st);
        const sSvg = loaded.mod.render({ ...st, theme: st.theme || 'light' });
        tiles.push({ label: `State: ${tag}`, svg: sSvg, bg: '#ffffff', cardBg: '#ffffff', ink: '#171717', border: '#d4d4d8' });
      }
    }
  } else {
    tiles.push({ label: 'Display (Light)', svg: loaded.svg, bg: '#ffffff', cardBg: '#ffffff', ink: '#171717', border: '#d4d4d8' });
    tiles.push({ label: 'Dark Surface Test', svg: loaded.svg, bg: '#14161a', cardBg: '#14161a', ink: '#f3f4f6', border: '#2d323b' });
    tiles.push({ label: 'Detail Crop (2x)', svg: makeCropSvg(loaded.svg, zoom), bg: '#ffffff', cardBg: '#ffffff', ink: '#171717', border: '#d4d4d8' });
  }

  const lintResult = lintSvg(loaded.svg, { meta: loaded.meta });
  const cols = tiles.length >= 4 ? 3 : tiles.length;
  const tileW = 380;
  const tileH = 290;
  const gap = 16;
  const headerH = 28;
  const footerH = 32;
  const rows = Math.ceil(tiles.length / cols);
  const sheetW = gap + cols * (tileW + gap);
  const sheetH = gap + rows * (tileH + headerH + gap) + footerH;

  let usedRenderer = '';
  const cells = tiles
    .map((tile, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const x = gap + col * (tileW + gap);
      const y = gap + row * (tileH + headerH + gap);
      const { uri, renderer: rName } = pngDataUri(tile.svg, { scale: 2, bg: tile.bg, renderer });
      usedRenderer = rName;
      return `
      <g transform="translate(${x} ${y})">
        <rect x="0" y="0" width="${tileW}" height="${tileH + headerH}" rx="8" fill="${tile.cardBg}" stroke="${tile.border}"/>
        <text x="12" y="19" fill="${tile.ink}" font-family="Adwaita Sans, Liberation Sans, Arimo, sans-serif" font-size="12" font-weight="600">${tile.label}</text>
        <image x="8" y="${headerH}" width="${tileW - 16}" height="${tileH - 8}" preserveAspectRatio="xMidYMid meet" href="${uri}"/>
      </g>`;
    })
    .join('');

  const { viewBox } = parseSvgSize(loaded.svg);
  const statusText = `viewBox: ${viewBox.join(' ')} | lint: ${lintResult.errors} errors, ${lintResult.warnings} warnings | renderer: ${usedRenderer}`;
  return {
    sheetSvg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${sheetW} ${sheetH}" width="${sheetW}" height="${sheetH}">
      <rect x="0" y="0" width="${sheetW}" height="${sheetH}" fill="#f4f4f5"/>
      ${cells}
      <text x="${gap}" y="${sheetH - 12}" fill="#52525b" font-family="Adwaita Mono, Liberation Mono, DejaVu Sans Mono, monospace" font-size="11">${statusText}</text>
    </svg>`,
    lint: lintResult,
  };
}

// ---------------------------------------------------------------------------
// Command dispatch
// ---------------------------------------------------------------------------

function usage() {
  console.log(`kisometric - isometric technical drawing CLI

Commands:
  lint <svg|scene.mjs> [--state <json>] [--strict] [--json]
  render <svg|scene.mjs> -o <out.png> [--scale 2] [--bg #ffffff] [--theme light|dark] [--state <json>] [--renderer name]
  sheet <svg|scene.mjs> -o <out.png> [--states <json-array>] [--zoom x,y,w,h] [--renderer name]
  demo -o <dir> [--renderer name]`);
}

async function main() {
  const { cmd, positional, flags } = parseArgs(process.argv.slice(2));
  if (!cmd || cmd === '--help' || cmd === '-h') {
    usage();
    process.exit(0);
  }

  const stateObj = typeof flags.state === 'string' ? JSON.parse(flags.state) : {};
  if (typeof flags.theme === 'string') {
    stateObj.theme = flags.theme;
  }

  if (cmd === 'lint') {
    const input = positional[0];
    if (!input) throw new Error('lint requires an input .svg or .mjs path');
    const loaded = await loadInput(input, stateObj);
    const report = lintSvg(loaded.svg, { meta: loaded.meta, strict: Boolean(flags.strict) });
    if (flags.json) {
      console.log(JSON.stringify(report, null, 2));
    } else {
      for (const f of report.findings) {
        console.log(`${f.severity.toUpperCase()} [${f.rule}] ${f.message}`);
      }
      console.log(`kisometric lint: ${report.errors} error(s), ${report.warnings} warning(s)`);
    }
    process.exit(report.ok ? 0 : 1);
  }

  if (cmd === 'render') {
    const input = positional[0];
    const out = flags.out;
    if (!input || !out) throw new Error('render requires <input> and -o <out.png>');
    const loaded = await loadInput(input, stateObj);
    const lintRes = lintSvg(loaded.svg, { meta: loaded.meta });
    if (!lintRes.ok) {
      for (const f of lintRes.findings) {
        console.error(`${f.severity.toUpperCase()} [${f.rule}] ${f.message}`);
      }
      process.exit(1);
    }
    const res = renderSvgToPng(loaded.svg, out, {
      scale: flags.scale || 2,
      bg: flags.bg || (stateObj.theme === 'dark' ? '#14161a' : '#ffffff'),
      renderer: typeof flags.renderer === 'string' ? flags.renderer : null,
    });
    console.log(`rendered ${res.path} (${res.width}x${res.height} via ${res.renderer})`);
    return;
  }

  if (cmd === 'sheet') {
    const input = positional[0];
    const out = flags.out;
    if (!input || !out) throw new Error('sheet requires <input> and -o <out.png>');
    const loaded = await loadInput(input, stateObj);
    const states = typeof flags.states === 'string' ? JSON.parse(flags.states) : null;
    const zoom =
      typeof flags.zoom === 'string' ? flags.zoom.split(',').map(Number) : null;
    const renderer = typeof flags.renderer === 'string' ? flags.renderer : null;
    const { sheetSvg, lint: lintRes } = buildContactSheet(loaded, { states, zoom, renderer });
    const res = renderSvgToPng(sheetSvg, out, { scale: 1.5, renderer });
    console.log(`sheet ${res.path} (${res.width}x${res.height}, lint: ${lintRes.errors} errors, ${lintRes.warnings} warnings)`);
    process.exit(lintRes.ok ? 0 : 1);
  }

  if (cmd === 'demo') {
    const outDir = path.resolve(flags.out || '.');
    fs.mkdirSync(outDir, { recursive: true });
    const demoScene = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../assets/demo-rack.mjs');
    const lightLoaded = await loadInput(demoScene, { theme: 'light' });
    const darkLoaded = await loadInput(demoScene, { theme: 'dark' });

    for (const [tag, item] of [
      ['light', lightLoaded],
      ['dark', darkLoaded],
    ]) {
      const check = lintSvg(item.svg, { meta: item.meta, strict: true });
      if (!check.ok) {
        console.error(JSON.stringify(check, null, 2));
        process.exit(1);
      }
      fs.writeFileSync(path.join(outDir, `demo-${tag}.svg`), item.svg, 'utf8');
    }

    const demoStates = [
      { label: '0 active / 0 rsv', inUse: 0, reserved: 0 },
      { label: '4 active / 2 rsv', inUse: 4, reserved: 2 },
      { label: '8 active / 0 rsv', inUse: 8, reserved: 0 },
    ];
    const renderer = typeof flags.renderer === 'string' ? flags.renderer : null;
    const { sheetSvg } = buildContactSheet(lightLoaded, { states: demoStates, renderer });
    const pngRes = renderSvgToPng(sheetSvg, path.join(outDir, 'demo-sheet.png'), { scale: 1.5, renderer });
    console.log(`demo written to ${outDir}: demo-light.svg, demo-dark.svg, ${path.basename(pngRes.path)}`);
    return;
  }

  usage();
  process.exit(2);
}

const isEntry =
  process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);

if (isEntry) {
  main().catch((err) => {
    console.error(`kisometric: ${err.message}`);
    process.exit(2);
  });
}

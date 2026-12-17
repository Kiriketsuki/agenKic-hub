/**
 * Clean-room isometric technical drawing kernel in zero-dependency ES modules.
 *
 * World axes:
 * - +x runs down-right on screen
 * - +y runs down-left on screen
 * - +z runs straight up on screen
 * Camera looks from (+1, +1, +1) toward the origin.
 */

const COS30 = Math.sqrt(3) / 2;
const SIN30 = 0.5;
const TAU = Math.PI * 2;
const EPS = 1e-6;

/** @typedef {readonly [x: number, y: number]} Point2 */
/** @typedef {readonly [x: number, y: number, z: number]} Point3 */
/** @typedef {{ x: number, y: number, z: number, w: number, d: number, h: number, r?: number }} Box */
/** @typedef {{ x: number, y: number, z: number, radius: number, h: number, axis?: 'x'|'y'|'z' }} CylinderSpec */
/** @typedef {{ body?: string, left: string, right: string, edges: string, top: string, topFillRule?: 'nonzero'|'evenodd' }} Faces */

// ---------------------------------------------------------------------------
// Color space conversions & luminance-safe OKLab theme generation
// ---------------------------------------------------------------------------

/** Convert a #rgb or #rrggbb hex color into normalized [0..1] sRGB channels. */
export function hexToRgb(hex) {
  if (typeof hex !== 'string') {
    throw new TypeError(`Expected hex string, got ${typeof hex}`);
  }
  const clean = hex.trim().replace(/^#/, '');
  if (/^[0-9a-f]{3}$/i.test(clean)) {
    return [
      parseInt(clean[0] + clean[0], 16) / 255,
      parseInt(clean[1] + clean[1], 16) / 255,
      parseInt(clean[2] + clean[2], 16) / 255,
    ];
  }
  if (/^[0-9a-f]{6}$/i.test(clean)) {
    return [
      parseInt(clean.slice(0, 2), 16) / 255,
      parseInt(clean.slice(2, 4), 16) / 255,
      parseInt(clean.slice(4, 6), 16) / 255,
    ];
  }
  throw new RangeError(`Unsupported hex color "${hex}". Use #rgb or #rrggbb.`);
}

const srgbToLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const linearToSrgb = (c) => {
  const clamped = Math.max(0, Math.min(1, c));
  return clamped <= 0.0031308 ? 12.92 * clamped : 1.055 * clamped ** (1 / 2.4) - 0.055;
};

/** Format [0..1] sRGB channels as #rrggbb. */
export function rgbToHex([r, g, b]) {
  const toByte = (v) =>
    Math.round(Math.max(0, Math.min(1, v)) * 255)
      .toString(16)
      .padStart(2, '0');
  return `#${toByte(r)}${toByte(g)}${toByte(b)}`;
}

/** Convert #rgb/#rrggbb to OKLab [L, a, b]. */
export function hexToOklab(hex) {
  const [r, g, b] = hexToRgb(hex).map(srgbToLinear);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

/** Convert OKLab [L, a, b] back to #rrggbb (gamut-clamped sRGB). */
export function oklabToHex([L, a, b]) {
  const l_ = L + 0.3963377774 * a + 0.2158037573 * b;
  const m_ = L - 0.1055613458 * a - 0.0638541728 * b;
  const s_ = L - 0.0894841775 * a - 1.291485548 * b;
  const l = l_ ** 3;
  const m = m_ ** 3;
  const s = s_ ** 3;
  return rgbToHex([
    linearToSrgb(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    linearToSrgb(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    linearToSrgb(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
  ]);
}

/** Return perceptual OKLab lightness L in [0, 1]. */
export const oklabLuminance = (hex) => hexToOklab(hex)[0];

/** Mix two hex colors in OKLab with weight `t` in [0, 1] toward `b`. */
export function oklabMix(hexA, hexB, t) {
  const w = Math.max(0, Math.min(1, t));
  const [L1, a1, b1] = hexToOklab(hexA);
  const [L2, a2, b2] = hexToOklab(hexB);
  return oklabToHex([L1 + (L2 - L1) * w, a1 + (a2 - a1) * w, b1 + (b2 - b1) * w]);
}

/**
 * Derive static hex role tokens and optional live CSS token overrides.
 *
 * Guarantees L(top) > L(left) > L(right) in both light and dark modes so
 * top-down lighting never inverts on dark surfaces.
 *
 * @param {{ surface?: string, ink?: string, accent?: string | null, mode?: 'auto'|'light'|'dark' }} [opts]
 */
export function createTheme({ surface, ink, accent = null, mode = 'auto' } = {}) {
  const resolvedMode =
    mode === 'light' || mode === 'dark'
      ? mode
      : surface
        ? oklabLuminance(surface) < 0.5
          ? 'dark'
          : 'light'
        : 'light';

  const surf = rgbToHex(hexToRgb(surface || (resolvedMode === 'dark' ? '#14161a' : '#ffffff')));
  const textInk = rgbToHex(hexToRgb(ink || (resolvedMode === 'dark' ? '#f3f4f6' : '#171717')));
  const rawAccent = rgbToHex(hexToRgb(accent || textInk));

  const surfL = oklabLuminance(surf);
  const isDark = resolvedMode === 'dark';

  // Neutral face roles: keep steps small so line weights lead.
  const top = isDark ? oklabMix(surf, textInk, 0.13) : surf;
  const left = isDark ? oklabMix(surf, textInk, 0.065) : oklabMix(surf, textInk, 0.04);
  const right = isDark ? surf : oklabMix(surf, textInk, 0.09);
  const edge = oklabMix(surf, textInk, isDark ? 0.44 : 0.34);
  const etch = oklabMix(surf, textInk, isDark ? 0.22 : 0.17);
  const muted = oklabMix(surf, textInk, isDark ? 0.62 : 0.56);

  // Pull accent away from surface luminance if too close so faces stay ordered.
  let accentTarget = rawAccent;
  const accL = oklabLuminance(rawAccent);
  if (isDark && accL < surfL + 0.18) {
    accentTarget = oklabMix(rawAccent, textInk, 0.45);
  } else if (!isDark && accL > surfL - 0.18) {
    accentTarget = oklabMix(rawAccent, textInk, 0.45);
  }

  const accentTop = isDark ? oklabMix(surf, accentTarget, 0.28) : oklabMix(surf, accentTarget, 0.09);
  const accentLeft = isDark ? oklabMix(surf, accentTarget, 0.18) : oklabMix(surf, accentTarget, 0.17);
  const accentRight = isDark ? oklabMix(surf, accentTarget, 0.09) : oklabMix(surf, accentTarget, 0.27);
  const accentEdge = isDark ? oklabMix(accentTarget, '#ffffff', 0.12) : rawAccent;

  return {
    mode: resolvedMode,
    surface: surf,
    ink: textInk,
    accent: rawAccent,
    top,
    left,
    right,
    edge,
    etch,
    muted,
    accentTop,
    accentLeft,
    accentRight,
    accentEdge,
  };
}

/**
 * Emit portable SVG CSS rules.
 *
 * Base rules use resolved static hex values so static renderers (resvg,
 * rsvg-convert, PDF tools) render accurately without modern CSS support.
 * Dynamic custom-property mixing stays inside `@supports` for host browsers.
 */
export function themeStyles(
  theme,
  {
    liveTokens = true,
    strokeWidth = 1,
    fontSize = 11,
    fontFamily = "system-ui, -apple-system, 'Liberation Sans', Arimo, 'DejaVu Sans', Arial, sans-serif",
  } = {},
) {
  const isDark = theme.mode === 'dark';
  const base = `
  .iso {
    color: ${theme.ink};
    font-size: ${fontSize}px;
    font-family: ${fontFamily};
    stroke-width: ${strokeWidth};
    stroke-linecap: round;
    stroke-linejoin: miter;
  }
  .top { fill: ${theme.top}; stroke: none; }
  .left { fill: ${theme.left}; stroke: none; }
  .right { fill: ${theme.right}; stroke: none; }
  .edges, .rim, .route, .dimension, .leader { fill: none; stroke: ${theme.edge}; }
  .etch, .hatch, .guide { fill: none; stroke: ${theme.etch}; }
  .guide { stroke-dasharray: 3 3; }
  .arrow { fill: ${theme.edge}; stroke: none; }
  .on .top, .partial .top { fill: ${theme.accentTop}; }
  .on .left, .partial .left { fill: ${theme.accentLeft}; }
  .on .right, .partial .right { fill: ${theme.accentRight}; }
  .on .edges, .partial .edges, .on .rim, .partial .rim { stroke: ${theme.accentEdge}; }
  .on .arrow, .partial .arrow { fill: ${theme.accentEdge}; stroke: none; }
  .partial .edges { stroke-dasharray: 2.5 2.5; }
  .off .edges { stroke: ${theme.etch}; }
  .light-on { fill: ${theme.accentEdge}; stroke: none; }
  .light-off { fill: ${theme.etch}; stroke: none; }
  .anchor { fill: ${theme.surface}; stroke: ${theme.edge}; }
  .callout-name, .dim-label { fill: ${theme.muted}; stroke: none; }
  .callout-value, .dim-text { fill: ${theme.ink}; stroke: none; font-variant-numeric: tabular-nums; }
  .callout-value { font-weight: 600; }`;

  if (!liveTokens) {
    return `<style>${base}\n</style>`;
  }

  const liveNeutral = isDark
    ? `--iso-top: color-mix(in oklab, var(--iso-surface), var(--iso-ink) 13%);
      --iso-left: color-mix(in oklab, var(--iso-surface), var(--iso-ink) 6.5%);
      --iso-right: var(--iso-surface);`
    : `--iso-top: var(--iso-surface);
      --iso-left: color-mix(in oklab, var(--iso-surface), var(--iso-ink) 4%);
      --iso-right: color-mix(in oklab, var(--iso-surface), var(--iso-ink) 9%);`;

  const liveAccent = isDark
    ? `--iso-top: color-mix(in oklab, var(--iso-surface), var(--iso-accent) 28%);
      --iso-left: color-mix(in oklab, var(--iso-surface), var(--iso-accent) 18%);
      --iso-right: color-mix(in oklab, var(--iso-surface), var(--iso-accent) 9%);
      --iso-edge: color-mix(in oklab, var(--iso-accent), #ffffff 12%);`
    : `--iso-top: color-mix(in oklab, var(--iso-surface), var(--iso-accent) 9%);
      --iso-left: color-mix(in oklab, var(--iso-surface), var(--iso-accent) 17%);
      --iso-right: color-mix(in oklab, var(--iso-surface), var(--iso-accent) 27%);
      --iso-edge: var(--iso-accent);`;

  return `<style>${base}
  @supports (color: color-mix(in oklab, white, black)) {
    .iso {
      --iso-surface: ${theme.surface};
      --iso-ink: ${theme.ink};
      --iso-accent: ${theme.accent};
      ${liveNeutral}
      --iso-edge: color-mix(in oklab, var(--iso-surface), var(--iso-ink) ${isDark ? 44 : 34}%);
      --iso-etch: color-mix(in oklab, var(--iso-surface), var(--iso-ink) ${isDark ? 22 : 17}%);
      --iso-muted: color-mix(in oklab, var(--iso-surface), var(--iso-ink) ${isDark ? 62 : 56}%);
      color: var(--iso-ink);
    }
    .on, .partial {
      ${liveAccent}
    }
    .off { --iso-edge: var(--iso-etch); }
    .top, .on .top, .partial .top { fill: var(--iso-top); }
    .left, .on .left, .partial .left { fill: var(--iso-left); }
    .right, .on .right, .partial .right { fill: var(--iso-right); }
    .edges, .rim, .route, .dimension, .leader, .on .edges, .partial .edges, .on .rim, .partial .rim, .off .edges { stroke: var(--iso-edge); }
    .etch, .hatch, .guide { stroke: var(--iso-etch); }
    .arrow { fill: var(--iso-edge); }
    .on .arrow, .partial .arrow, .light-on { fill: var(--iso-accent); }
    .light-off { fill: var(--iso-etch); }
    .anchor { fill: var(--iso-surface); stroke: var(--iso-edge); }
    .callout-name, .dim-label { fill: var(--iso-muted); }
    .callout-value, .dim-text { fill: var(--iso-ink); }
  }
</style>`;
}

// ---------------------------------------------------------------------------
// Bounds, validation & framing
// ---------------------------------------------------------------------------

/** Compute the axis-aligned bounding Box for a Box or CylinderSpec. */
export function cylinderBounds({ x, y, z, radius, h, axis = 'z' }) {
  if (!Number.isFinite(radius) || radius <= 0 || !Number.isFinite(h) || h <= 0) {
    throw new RangeError('Cylinder requires finite positive radius and h');
  }
  if (axis === 'x') {
    return { x, y: y - radius, z: z - radius, w: h, d: 2 * radius, h: 2 * radius };
  }
  if (axis === 'y') {
    return { x: x - radius, y, z: z - radius, w: 2 * radius, d: h, h: 2 * radius };
  }
  if (axis === 'z') {
    return { x: x - radius, y: y - radius, z, w: 2 * radius, d: 2 * radius, h };
  }
  throw new RangeError(`Unsupported cylinder axis "${axis}". Use "x", "y", or "z".`);
}

function asBox(item) {
  if (item && typeof item.radius === 'number' && item.w === undefined) {
    return cylinderBounds(item);
  }
  return item;
}

function assertBox(box) {
  const b = asBox(box);
  if (!b || typeof b !== 'object') {
    throw new TypeError('Box must be an object with { x, y, z, w, d, h }');
  }
  for (const key of ['x', 'y', 'z', 'w', 'd', 'h']) {
    if (!Number.isFinite(b[key])) {
      throw new RangeError(`Box property "${key}" must be finite, got ${b[key]}`);
    }
  }
  if (b.w < 0 || b.d < 0 || b.h < 0) {
    throw new RangeError(`Box extents (w, d, h) must be non-negative: ${JSON.stringify(b)}`);
  }
  return b;
}

const boxCorners = ({ x, y, z, w, d, h }) =>
  [0, w].flatMap((dx) => [0, d].flatMap((dy) => [0, h].map((dz) => [x + dx, y + dy, z + dz])));

/**
 * Compute uniform scale and origin that fit `boxes` into `width` with optional
 * directional margins (`{ top, right, bottom, left }`) around the drawing.
 */
export function fit(boxes, { width, pad = 16, margins = {} } = {}) {
  if (!Array.isArray(boxes) || boxes.length === 0) {
    throw new RangeError('fit() requires a non-empty array of boxes');
  }
  if (!Number.isFinite(width) || width <= 0) {
    throw new RangeError(`fit() requires finite positive width, got ${width}`);
  }
  if (!Number.isFinite(pad) || pad < 0) {
    throw new RangeError(`fit() requires non-negative pad, got ${pad}`);
  }
  const mt = margins.top ?? 0;
  const mr = margins.right ?? 0;
  const mb = margins.bottom ?? 0;
  const ml = margins.left ?? 0;
  const usableWidth = width - 2 * pad - ml - mr;
  if (usableWidth <= 0) {
    throw new RangeError(`fit() usable width (${usableWidth}) must exceed 0 after pad and margins`);
  }

  const normalized = boxes.map(assertBox);
  const unitIso = (x, y, z) => [(x - y) * COS30, (x + y) * SIN30 - z];
  const pts = normalized.flatMap((box) => boxCorners(box).map(([x, y, z]) => unitIso(x, y, z)));

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const [px, py] of pts) {
    if (px < minX) minX = px;
    if (px > maxX) maxX = px;
    if (py < minY) minY = py;
    if (py > maxY) maxY = py;
  }

  const spanX = maxX - minX;
  if (spanX <= 1e-9) {
    throw new RangeError('fit() geometry has zero horizontal span');
  }

  const scale = usableWidth / spanX;
  const originX = pad + ml - minX * scale;
  const originY = pad + mt - minY * scale;
  const contentHeight = (maxY - minY) * scale;
  const height = Math.ceil(contentHeight + 2 * pad + mt + mb);

  return {
    scale,
    origin: [originX, originY],
    width,
    height,
    contentBounds: {
      minX: pad + ml,
      maxX: pad + ml + usableWidth,
      minY: pad + mt,
      maxY: pad + mt + contentHeight,
    },
  };
}

/**
 * Deduplicated rounded-rectangle perimeter on the ground plane starting at
 * the leftmost vertex (+y/-x) through the front vertex (+x/+y).
 *
 * Returns `{ points, mid, split }` where `points[0..split]` faces the viewer
 * and `points[mid]` sits at the front corner.
 */
export function rrect(x, y, w, d, r = 0, n = 8) {
  const clampedR = Math.max(0, Math.min(r, w / 2, d / 2));
  if (clampedR <= 1e-9) {
    return {
      points: [
        [x, y + d],
        [x + w, y + d],
        [x + w, y],
        [x, y],
      ],
      mid: 1,
      split: 2,
    };
  }

  const arcs = [
    [x + clampedR, y + d - clampedR, 135, 90],
    [x + w - clampedR, y + d - clampedR, 90, 0],
    [x + w - clampedR, y + clampedR, 0, -45],
    [x + w - clampedR, y + clampedR, -45, -90],
    [x + clampedR, y + clampedR, -90, -180],
    [x + clampedR, y + d - clampedR, -180, -225],
  ];

  const points = [];
  let midPoint = null;
  let splitPoint = null;

  arcs.forEach(([cx, cy, fromDeg, toDeg], arcIdx) => {
    let steps = Math.max(2, Math.round((n * Math.abs(toDeg - fromDeg)) / 90));
    if (arcIdx === 1 && steps % 2) steps += 1;
    for (let s = 0; s <= steps; s++) {
      const ang = ((fromDeg + ((toDeg - fromDeg) * s) / steps) * Math.PI) / 180;
      const pt = [cx + clampedR * Math.cos(ang), cy + clampedR * Math.sin(ang)];
      const prev = points[points.length - 1];
      if (!prev || Math.hypot(pt[0] - prev[0], pt[1] - prev[1]) > 1e-9) {
        points.push(pt);
      }
      if (arcIdx === 1 && s === steps / 2) {
        midPoint = points[points.length - 1];
      }
      if (arcIdx === 2 && s === steps) {
        splitPoint = points[points.length - 1];
      }
    }
  });

  // Drop closing point if coincident with start point.
  if (
    points.length > 1 &&
    Math.hypot(points[0][0] - points[points.length - 1][0], points[0][1] - points[points.length - 1][1]) < 1e-9
  ) {
    points.pop();
  }

  return {
    points,
    mid: points.indexOf(midPoint),
    split: points.indexOf(splitPoint),
  };
}

/**
 * Order items back-to-front using axis-separation precedence and center-depth fallback.
 */
export function depthSort(items, boxOf = (item) => item, { eps = EPS } = {}) {
  const boxes = items.map((item) => assertBox(boxOf(item)));
  const behind = (a, b) =>
    a.x + a.w <= b.x + eps || a.y + a.d <= b.y + eps || a.z + a.h <= b.z + eps;
  const centerDepth = ({ x, y, z, w, d, h }) => x + w / 2 + y + d / 2 + z + h / 2;

  const remaining = items.map((_, i) => i);
  const sorted = [];
  while (remaining.length) {
    const free = remaining.filter((i) =>
      remaining.every((j) => j === i || !(behind(boxes[j], boxes[i]) && !behind(boxes[i], boxes[j]))),
    );
    const candidates = free.length ? free : remaining;
    const pick = candidates.reduce((best, idx) =>
      centerDepth(boxes[idx]) < centerDepth(boxes[best]) ? idx : best,
    );
    sorted.push(items[pick]);
    remaining.splice(remaining.indexOf(pick), 1);
  }
  return sorted;
}

/** Detect strictly overlapping pairs among 3D axis-aligned boxes. */
export function detectIntersections(items, boxOf = (item) => item, { eps = EPS } = {}) {
  const boxes = items.map((item) => assertBox(boxOf(item)));
  const overlaps1D = (a0, aLen, b0, bLen) => Math.min(a0 + aLen, b0 + bLen) - Math.max(a0, b0) > eps;
  const hits = [];
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i];
      const b = boxes[j];
      if (
        overlaps1D(a.x, a.w, b.x, b.w) &&
        overlaps1D(a.y, a.d, b.y, b.d) &&
        overlaps1D(a.z, a.h, b.z, b.h)
      ) {
        hits.push({ i, j, a: items[i], b: items[j] });
      }
    }
  }
  return hits;
}

// ---------------------------------------------------------------------------
// 2D segment helpers & SVG helpers
// ---------------------------------------------------------------------------

const cross2 = (ax, ay, bx, by) => ax * by - ay * bx;
const dot2 = (ax, ay, bx, by) => ax * bx + ay * by;

function normalizeAngle(theta) {
  let a = theta % TAU;
  if (a < 0) a += TAU;
  return a;
}

/** Check whether `target` falls strictly inside arc `(start, start + Math.PI)`. */
function unwrapInsideArc(target, start, end) {
  let a = normalizeAngle(target);
  const s = normalizeAngle(start);
  if (a < s) a += TAU;
  if (a > s + EPS && a < s + Math.PI - EPS) {
    return start + (a - s);
  }
  a = normalizeAngle(target + Math.PI);
  if (a < s) a += TAU;
  if (a > s + EPS && a < s + Math.PI - EPS) {
    return start + (a - s);
  }
  return null;
}

function segmentOrderComparison(segA, segB, eps = EPS) {
  const u = ([x, y]) => x - y;
  const d = ([x, y]) => x + y;
  const uA0 = u(segA.a);
  const uA1 = u(segA.b);
  const uB0 = u(segB.a);
  const uB1 = u(segB.b);

  const lo = Math.max(Math.min(uA0, uA1), Math.min(uB0, uB1));
  const hi = Math.min(Math.max(uA0, uA1), Math.max(uB0, uB1));
  if (hi - lo <= eps) return 0;

  const uMid = (lo + hi) / 2;
  const depthAt = (seg, targetU) => {
    const u0 = u(seg.a);
    const u1 = u(seg.b);
    const du = u1 - u0;
    if (Math.abs(du) <= eps) return (d(seg.a) + d(seg.b)) / 2;
    const t = Math.max(0, Math.min(1, (targetU - u0) / du));
    return d(seg.a) + t * (d(seg.b) - d(seg.a));
  };

  const diff = depthAt(segA, uMid) - depthAt(segB, uMid);
  if (diff < -eps) return -1;
  if (diff > eps) return 1;
  return 0;
}

/** Topological depth sort for visible vertical walls of a simple polygon. */
function sortWallsBackToFront(walls) {
  const n = walls.length;
  const behind = Array.from({ length: n }, () => new Set());
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      const cmp = segmentOrderComparison(walls[i], walls[j]);
      if (cmp < 0) behind[j].add(i); // wall i is behind wall j
      else if (cmp > 0) behind[i].add(j); // wall j is behind wall i
    }
  }
  const midDepth = (w) => (w.a[0] + w.a[1] + w.b[0] + w.b[1]) / 2;
  const remaining = walls.map((_, i) => i);
  const out = [];
  while (remaining.length) {
    const ready = remaining.filter((i) => [...behind[i]].every((dep) => !remaining.includes(dep)));
    const pool = ready.length ? ready : remaining;
    const next = pool.reduce((best, idx) => (midDepth(walls[idx]) < midDepth(walls[best]) ? idx : best));
    out.push(walls[next]);
    remaining.splice(remaining.indexOf(next), 1);
  }
  return out;
}

/** Render standard `{ body, left, right, edges, top }` faces in seam-free order. */
export function renderSolid(faces, { cls = '', extra = '', undercoatClass = 'left' } = {}) {
  const wrapStart = cls ? `<g class="${cls}">` : '';
  const wrapEnd = cls ? '</g>' : '';
  const parts = [];
  if (faces.body) {
    parts.push(`<path class="${undercoatClass}" d="${faces.body}"/>`);
  }
  if (faces.left) {
    parts.push(`<path class="left" d="${faces.left}"/>`);
  }
  if (faces.right) {
    parts.push(`<path class="right" d="${faces.right}"/>`);
  }
  if (faces.top) {
    const rule = faces.topFillRule === 'evenodd' ? ' fill-rule="evenodd"' : '';
    parts.push(`<path class="top"${rule} d="${faces.top}"/>`);
  }
  if (faces.edges) {
    parts.push(`<path class="edges" d="${faces.edges}"/>`);
  }
  if (extra) parts.push(extra);
  return `${wrapStart}${parts.join('')}${wrapEnd}`;
}

/** Render an `extrude()` result with per-wall painter order to avoid concave bleed. */
export function renderExtrude(ext, { cls = '', extra = '' } = {}) {
  const wrapStart = cls ? `<g class="${cls}">` : '';
  const wrapEnd = cls ? '</g>' : '';
  const walls = ext.wallLayers
    .map((layer) => `<path class="${layer.side}" d="${layer.fill}"/><path class="edges" d="${layer.edges}"/>`)
    .join('');
  return `${wrapStart}${walls}<path class="top" d="${ext.top}"/><path class="edges" d="${ext.top}"/>${extra}${wrapEnd}`;
}

// ---------------------------------------------------------------------------
// Projection factory
// ---------------------------------------------------------------------------

/**
 * Create an isometric projector with baked scale and origin.
 *
 * @param {{ scale?: number, origin?: Point2, precision?: number }} [opts]
 */
export function createIso({ scale = 1, origin = [0, 0], precision = 2 } = {}) {
  const [ox, oy] = origin;
  const pow = 10 ** precision;
  const round = (val) => {
    const r = Math.round(val * pow) / pow;
    return Object.is(r, -0) ? 0 : r;
  };
  const fmtPt = ([px, py]) => `${round(px)} ${round(py)}`;

  /** Project world point (x, y, z) to screen coordinates [px, py]. */
  const iso = (x, y, z = 0) => [
    ox + (x - y) * COS30 * scale,
    oy + ((x + y) * SIN30 - z) * scale,
  ];

  /** Convert world delta (dx, dy, dz) into screen translation `{ x, y }`. */
  const shift = (dx = 0, dy = 0, dz = 0) => {
    const [x0, y0] = iso(0, 0, 0);
    const [x1, y1] = iso(dx, dy, dz);
    return { x: round(x1 - x0), y: round(y1 - y0) };
  };

  /** Encode screen points as SVG path data. */
  const pathOf = (points, close = true) =>
    points.length ? `M${points.map(fmtPt).join('L')}${close ? 'Z' : ''}` : '';

  /** Segment between two projected points. */
  const seg = (a, b) => `M${fmtPt(a)}L${fmtPt(b)}`;

  /** Projected polygon through world corners. */
  const face = (corners) => pathOf(corners.map(([x, y, z]) => iso(x, y, z)));

  /** Flat horizontal rectangle at elevation z. */
  const quad = (x, y, w, d, z = 0) =>
    face([
      [x, y, z],
      [x + w, y, z],
      [x + w, y + d, z],
      [x, y + d, z],
    ]);

  /** Rounded horizontal contour at elevation z. */
  const outline = (x, y, w, d, r = 0, z = 0) =>
    pathOf(rrect(x, y, w, d, r).points.map(([px, py]) => iso(px, py, z)));

  /** Compute SVG sweep flag (0 or 1) using midpoint deflection on screen. */
  const arcSweep = (pStart, pMid, pEnd) => {
    const chordX = pEnd[0] - pStart[0];
    const chordY = pEnd[1] - pStart[1];
    const midX = pMid[0] - pStart[0];
    const midY = pMid[1] - pStart[1];
    return cross2(chordX, chordY, midX, midY) < 0 ? 1 : 0;
  };

  /**
   * Compute exact screen ellipse parameters for a world circle of radius `r`
   * centered at `center` lying in plane `'x'`, `'y'`, or `'z'`.
   */
  function projectedEllipse(plane, [cx, cy, cz], radius) {
    if (!Number.isFinite(radius) || radius <= 0) {
      throw new RangeError(`Circle radius must be positive, got ${radius}`);
    }
    const cScreen = iso(cx, cy, cz);
    const basis3 = {
      z: [
        [radius, 0, 0],
        [0, radius, 0],
      ],
      x: [
        [0, radius, 0],
        [0, 0, radius],
      ],
      y: [
        [radius, 0, 0],
        [0, 0, radius],
      ],
    }[plane];
    if (!basis3) {
      throw new RangeError(`Unsupported plane "${plane}". Use "x", "y", or "z".`);
    }

    const [[ux3, uy3, uz3], [vx3, vy3, vz3]] = basis3;
    const pU = iso(cx + ux3, cy + uy3, cz + uz3);
    const pV = iso(cx + vx3, cy + vy3, cz + vz3);
    const U = [pU[0] - cScreen[0], pU[1] - cScreen[1]];
    const V = [pV[0] - cScreen[0], pV[1] - cScreen[1]];

    // Symmetric 2x2 covariance G = [U V][U V]^T for exact ellipse axes.
    const a = U[0] * U[0] + V[0] * V[0];
    const b = U[0] * U[1] + V[0] * V[1];
    const c = U[1] * U[1] + V[1] * V[1];
    const disc = Math.hypot(a - c, 2 * b);
    const rx = Math.sqrt(Math.max(0, (a + c + disc) / 2));
    const ry = Math.sqrt(Math.max(0, (a + c - disc) / 2));
    const rotDeg =
      Math.abs(b) < 1e-12 && Math.abs(a - c) < 1e-12
        ? 0
        : (0.5 * Math.atan2(2 * b, a - c) * 180) / Math.PI;

    const pointAt = (theta) => [
      cScreen[0] + U[0] * Math.cos(theta) + V[0] * Math.sin(theta),
      cScreen[1] + U[1] * Math.cos(theta) + V[1] * Math.sin(theta),
    ];

    return {
      cx: round(cScreen[0]),
      cy: round(cScreen[1]),
      rx: round(rx),
      ry: round(ry),
      rotDeg: round(rotDeg),
      U,
      V,
      center: cScreen,
      pointAt,
    };
  }

  /**
   * Format an SVG elliptical arc segment from `thetaStart` to `thetaEnd`
   * along an ellipse (assuming |thetaEnd - thetaStart| <= Math.PI).
   */
  const ellipseArcCmd = (ell, thetaStart, thetaEnd, move = false) => {
    const p0 = ell.pointAt(thetaStart);
    const pMid = ell.pointAt((thetaStart + thetaEnd) / 2);
    const p1 = ell.pointAt(thetaEnd);
    const sweep = arcSweep(p0, pMid, p1);
    const prefix = move ? `M${fmtPt(p0)}` : '';
    return `${prefix}A${ell.rx} ${ell.ry} ${ell.rotDeg} 0 ${sweep} ${fmtPt(p1)}`;
  };

  /**
   * Closed exact two-arc elliptical circle on plane `'x'`, `'y'`, or `'z'`.
   */
  function ring(plane, center, radius) {
    const ell = projectedEllipse(plane, center, radius);
    return `${ellipseArcCmd(ell, 0, Math.PI, true)}${ellipseArcCmd(ell, Math.PI, TAU, false)}Z`;
  }

  /**
   * Solid rectangular or rounded-corner slab.
   * Includes a closed front undercoat `body` to eliminate anti-aliased seams.
   */
  function slab(box, { frontEdge = true } = {}) {
    const { x, y, z, w, d, h, r = 0 } = assertBox(box);
    const { points, mid, split } = rrect(x, y, w, d, r);
    const front = points.slice(0, split + 1);
    const low = front.map(([px, py]) => iso(px, py, z));
    const high = front.map(([px, py]) => iso(px, py, z + h));
    const topPts = points.map(([px, py]) => iso(px, py, z + h));
    const uprightIdx = frontEdge ? [0, mid, split] : [0, split];
    const topPath = pathOf(topPts);

    return {
      body: pathOf([...low, ...high.slice().reverse()]),
      left: pathOf([...low.slice(0, mid + 1), ...high.slice(0, mid + 1).reverse()]),
      right: pathOf([...low.slice(mid), ...high.slice(mid).reverse()]),
      top: topPath,
      edges: `${pathOf(low, false)}${uprightIdx.map((i) => seg(low[i], high[i])).join('')}${topPath}`,
    };
  }

  /**
   * Smooth multi-axis cylinder using exact elliptical arcs along `'z'`, `'x'`, or `'y'`.
   *
   * Returns `{ body, left, right, top, edges, undercoatClass }`.
   */
  function cylinder({ x, y, z, radius, h, axis = 'z' }) {
    cylinderBounds({ x, y, z, radius, h, axis });

    const capOffset = {
      z: [0, 0, h],
      x: [h, 0, 0],
      y: [0, h, 0],
    }[axis];

    const baseCenter = [x, y, z];
    const capCenter = [x + capOffset[0], y + capOffset[1], z + capOffset[2]];

    const ellBase = projectedEllipse(axis, baseCenter, radius);
    const ellCap = projectedEllipse(axis, capCenter, radius);
    const E = [ellCap.center[0] - ellBase.center[0], ellCap.center[1] - ellBase.center[1]];

    // Silhouette tangent angles occur where Q'(theta) x E = 0.
    const tCand = Math.atan2(cross2(ellBase.V[0], ellBase.V[1], E[0], E[1]), cross2(ellBase.U[0], ellBase.U[1], E[0], E[1]));
    const rMid = [
      ellBase.U[0] * Math.cos(tCand + Math.PI / 2) + ellBase.V[0] * Math.sin(tCand + Math.PI / 2),
      ellBase.U[1] * Math.cos(tCand + Math.PI / 2) + ellBase.V[1] * Math.sin(tCand + Math.PI / 2),
    ];
    // Visible far silhouette lies on the -E side away from the visible cap.
    const t0 = dot2(rMid[0], rMid[1], E[0], E[1]) <= 0 ? tCand : tCand + Math.PI;
    const t1 = t0 + Math.PI;

    const barrelSpan = (aStart, aEnd) =>
      `${ellipseArcCmd(ellBase, aStart, aEnd, true)}` +
      `L${fmtPt(ellCap.pointAt(aEnd))}` +
      `${ellipseArcCmd(ellCap, aEnd, aStart, false)}Z`;

    const fullBarrel = barrelSpan(t0, t1);
    const capRing = ring(axis, capCenter, radius);
    const outerSilhouette =
      `${ellipseArcCmd(ellBase, t0, t1, true)}` +
      `${seg(ellBase.pointAt(t0), ellCap.pointAt(t0))}` +
      `${seg(ellBase.pointAt(t1), ellCap.pointAt(t1))}` +
      `${capRing}`;

    // Light-role split at equal angle (+45 deg) within local (u, v) plane.
    const splitTheta = unwrapInsideArc(Math.PI / 4, t0, t1);

    if (axis === 'z') {
      // +y side = left (mid tone), +x side = right (darkest), +z cap = top (lightest).
      let rightBarrel = '';
      if (splitTheta !== null) {
        const midA = (t0 + splitTheta) / 2;
        rightBarrel = Math.cos(midA) > Math.sin(midA) ? barrelSpan(t0, splitTheta) : barrelSpan(splitTheta, t1);
      }
      return {
        body: fullBarrel,
        undercoatClass: 'left',
        left: '',
        right: rightBarrel,
        top: capRing,
        edges: outerSilhouette,
      };
    }

    if (axis === 'x') {
      // Barrel top (+z) = top (lightest), barrel side (+y) = left (mid), +x cap = right (darkest).
      let sideHalf = '';
      if (splitTheta !== null) {
        const midA = (t0 + splitTheta) / 2;
        // Local coords (y = cos, z = sin): z > y means upper (+z) half -> undercoat is 'top'.
        sideHalf = Math.sin(midA) < Math.cos(midA) ? barrelSpan(t0, splitTheta) : barrelSpan(splitTheta, t1);
      }
      return {
        body: fullBarrel,
        undercoatClass: 'top',
        left: sideHalf,
        right: capRing,
        top: '',
        edges: outerSilhouette,
      };
    }

    // axis === 'y': barrel top (+z) = top, +y cap = left, barrel side (+x) = right.
    let rightHalf = '';
    if (splitTheta !== null) {
      const midA = (t0 + splitTheta) / 2;
      rightHalf = Math.sin(midA) < Math.cos(midA) ? barrelSpan(t0, splitTheta) : barrelSpan(splitTheta, t1);
    }
    return {
      body: fullBarrel,
      undercoatClass: 'top',
      left: capRing,
      right: rightHalf,
      top: '',
      edges: outerSilhouette,
    };
  }

  /**
   * Box with open top cavity and even-odd top rim cutout.
   * Outer corners support rounded fillets `r`.
   */
  function openBox({ x, y, z, w, d, h, wall, floor, r = 0 }) {
    assertBox({ x, y, z, w, d, h, r });
    if (!Number.isFinite(wall) || wall <= 0 || 2 * wall >= w || 2 * wall >= d) {
      throw new RangeError('openBox wall must satisfy 0 < 2 * wall < min(w, d)');
    }
    if (!Number.isFinite(floor) || floor < 0 || floor >= h) {
      throw new RangeError('openBox floor must satisfy 0 <= floor < h');
    }

    const outer = slab({ x, y, z, w, d, h, r });
    const ix = x + wall;
    const iy = y + wall;
    const iw = w - 2 * wall;
    const id = d - 2 * wall;
    const low = z + floor;
    const high = z + h;
    const rim = outline(ix, iy, iw, id, 0, high);
    const farCorner = iso(ix, iy, low);

    return {
      outer: {
        ...outer,
        top: `${outer.top} ${rim}`,
        topFillRule: 'evenodd',
      },
      rim,
      innerRight: face([
        [ix, iy, high],
        [ix, iy + id, high],
        [ix, iy + id, low],
        [ix, iy, low],
      ]),
      innerLeft: face([
        [ix, iy, high],
        [ix + iw, iy, high],
        [ix + iw, iy, low],
        [ix, iy, low],
      ]),
      floor: quad(ix, iy, iw, id, low),
      innerEdges:
        seg(farCorner, iso(ix, iy + id, low)) +
        seg(farCorner, iso(ix + iw, iy, low)) +
        seg(farCorner, iso(ix, iy, high)),
      inside: { x: ix, y: iy, z: low, w: iw, d: id, h: high - low },
    };
  }

  /**
   * Architectural / chassis cutaway decomposed into non-overlapping slabs for depthSort.
   */
  function cutawayParts({ x, y, z, w, d, h, wall, floor, roof = wall, openFace = 'left' }) {
    assertBox({ x, y, z, w, d, h });
    const parts = [];
    const innerH = h - floor - (roof > 0 ? roof : 0);
    if (innerH <= 0) {
      throw new RangeError('cutawayParts floor + roof must be less than h');
    }

    const floorSlab = { kind: 'cutaway', role: 'floor', box: { x, y, z, w, d, h: floor } };
    const backWall = {
      kind: 'cutaway',
      role: 'backWall',
      box: { x, y, z: z + floor, w, d: wall, h: h - floor - roof },
    };
    parts.push(floorSlab, backWall);

    const hasRightWall = openFace === 'left';
    const hasLeftBackWall = openFace === 'both' || openFace === 'right';

    if (hasRightWall) {
      parts.push({
        kind: 'cutaway',
        role: 'rightWall',
        box: { x: x + w - wall, y: y + wall, z: z + floor, w: wall, d: d - wall, h: h - floor - roof },
      });
    }
    if (hasLeftBackWall) {
      parts.push({
        kind: 'cutaway',
        role: 'leftSideWall',
        box: { x, y: y + wall, z: z + floor, w: wall, d: d - wall, h: h - floor - roof },
      });
    }
    if (openFace === 'right') {
      parts.push({
        kind: 'cutaway',
        role: 'frontWall',
        box: { x: x + wall, y: y + d - wall, z: z + floor, w: w - wall, d: wall, h: h - floor - roof },
      });
    }
    if (roof > 0) {
      const roofD = openFace === 'left' || openFace === 'both' ? Math.max(wall, wall * 1.5) : d;
      parts.push({
        kind: 'cutaway',
        role: 'roof',
        box: { x, y, z: z + h - roof, w, d: roofD, h: roof },
      });
    }

    const sorted = depthSort(parts, (p) => p.box).map((part) => ({
      ...part,
      faces: slab(part.box),
    }));

    const inside = {
      x: hasLeftBackWall ? x + wall : x,
      y: y + wall,
      z: z + floor,
      w: w - (hasRightWall ? wall : 0) - (hasLeftBackWall ? wall : 0),
      d: d - wall - (openFace === 'right' ? wall : 0),
      h: innerH,
    };

    return { parts: sorted, inside };
  }

  /**
   * Part that rises out of a flush surface slot.
   *
   * Bleed derives from `strokeWidth / scale` in pixels, and the bottom clip boundary
   * stays clamped to `z` so fully sunk parts never peek under the base line.
   */
  function rising(box, { strokeWidth = 1 } = {}) {
    const b = assertBox(box);
    const { x, y, z, w, d, h, r = 0 } = b;
    const worldBleed = (strokeWidth * 0.75) / scale;
    const { points, split } = rrect(x, y, w, d, r);

    const xLo = x - worldBleed;
    const xHi = x + w + worldBleed;
    const yLo = y - worldBleed;
    const yHi = y + d + worldBleed;
    const zTop = z + h + worldBleed;

    return {
      ...slab(b),
      base: pathOf(
        points.slice(0, split + 1).map(([px, py]) => iso(px, py, z)),
        false,
      ),
      silhouette: pathOf([
        iso(xLo, yHi, zTop),
        iso(xLo, yLo, zTop),
        iso(xHi, yLo, zTop),
        iso(xHi, yLo, z),
        iso(xHi, yHi, z),
        iso(xLo, yHi, z),
      ]),
      drop: round(h * scale),
    };
  }

  /**
   * Concave-safe polygon extrusion from `z` to `z + h`.
   * Computes outward normals, filters viewer-facing walls, and sorts them back-to-front.
   */
  function extrude(points, z, h) {
    if (!Array.isArray(points) || points.length < 3) {
      throw new RangeError('extrude() requires at least 3 ground points');
    }
    const area2 = points.reduce((sum, [ax, ay], i) => {
      const [bx, by] = points[(i + 1) % points.length];
      return sum + ax * by - bx * ay;
    }, 0);
    if (Math.abs(area2) <= 1e-9) {
      throw new RangeError('extrude() polygon has zero area');
    }

    const winding = Math.sign(area2);
    const edgeData = points.map((a, i) => {
      const b = points[(i + 1) % points.length];
      const nx = (b[1] - a[1]) * winding;
      const ny = (a[0] - b[0]) * winding;
      return { a, b, nx, ny, seen: nx + ny > EPS };
    });

    const visibleWalls = [];
    edgeData.forEach((wall, i) => {
      if (!wall.seen) return;
      const prev = edgeData[(i - 1 + edgeData.length) % edgeData.length];
      const next = edgeData[(i + 1) % edgeData.length];
      const side = Math.abs(wall.nx) > Math.abs(wall.ny) ? 'right' : 'left';
      const fill = pathOf([
        iso(wall.a[0], wall.a[1], z),
        iso(wall.b[0], wall.b[1], z),
        iso(wall.b[0], wall.b[1], z + h),
        iso(wall.a[0], wall.a[1], z + h),
      ]);
      let edges = seg(iso(wall.a[0], wall.a[1], z), iso(wall.b[0], wall.b[1], z));

      const turnAngle = (w1, w2) =>
        Math.abs(Math.atan2(w1.nx * w2.ny - w1.ny * w2.nx, w1.nx * w2.nx + w1.ny * w2.ny));
      if (!prev.seen || turnAngle(prev, wall) > 0.45) {
        edges += seg(iso(wall.a[0], wall.a[1], z), iso(wall.a[0], wall.a[1], z + h));
      }
      if (!next.seen || turnAngle(wall, next) > 0.45) {
        edges += seg(iso(wall.b[0], wall.b[1], z), iso(wall.b[0], wall.b[1], z + h));
      }

      visibleWalls.push({ ...wall, side, fill, edges });
    });

    const wallLayers = sortWallsBackToFront(visibleWalls);
    const left = wallLayers
      .filter((w) => w.side === 'left')
      .map((w) => w.fill)
      .join('');
    const right = wallLayers
      .filter((w) => w.side === 'right')
      .map((w) => w.fill)
      .join('');
    const edges = wallLayers.map((w) => w.edges).join('');
    const top = pathOf(points.map(([px, py]) => iso(px, py, z + h)));

    return { wallLayers, left, right, edges, top };
  }

  /**
   * Sloped wedge / prism within bounding box `{ x, y, z, w, d, h }`.
   * Supports `slope: '+y' | '+x' | '-y' | '-x'` indicating the downward slope direction.
   */
  function wedge({ x, y, z, w, d, h, slope = '+y' }) {
    assertBox({ x, y, z, w, d, h });
    const x1 = x + w;
    const y1 = y + d;
    const z1 = z + h;

    if (slope === '+y') {
      const slopeFace = face([
        [x, y, z1],
        [x1, y, z1],
        [x1, y1, z],
        [x, y1, z],
      ]);
      const rightTri = face([
        [x1, y, z],
        [x1, y1, z],
        [x1, y, z1],
      ]);
      const edges =
        seg(iso(x, y1, z), iso(x1, y1, z)) +
        seg(iso(x1, y1, z), iso(x1, y, z)) +
        seg(iso(x, y, z1), iso(x1, y, z1)) +
        seg(iso(x, y, z1), iso(x, y1, z)) +
        seg(iso(x1, y, z1), iso(x1, y1, z));
      return { left: '', right: rightTri, top: slopeFace, edges };
    }

    if (slope === '-y') {
      const slopeVisible = d > h + EPS;
      const leftFace = face([
        [x, y1, z],
        [x1, y1, z],
        [x1, y1, z1],
        [x, y1, z1],
      ]);
      const rightTri = face([
        [x1, y, z],
        [x1, y1, z],
        [x1, y1, z1],
      ]);
      const slopeFace = slopeVisible
        ? face([
            [x, y, z],
            [x1, y, z],
            [x1, y1, z1],
            [x, y1, z1],
          ])
        : '';
      const edges =
        seg(iso(x, y1, z), iso(x1, y1, z)) +
        seg(iso(x1, y1, z), iso(x1, y, z)) +
        seg(iso(x1, y1, z), iso(x1, y1, z1)) +
        seg(iso(x, y1, z), iso(x, y1, z1)) +
        seg(iso(x, y1, z1), iso(x1, y1, z1)) +
        (slopeVisible ? seg(iso(x, y, z), iso(x, y1, z1)) + seg(iso(x1, y, z), iso(x1, y1, z1)) : '');
      return { left: leftFace, right: rightTri, top: slopeFace, edges };
    }

    if (slope === '+x') {
      const leftTri = face([
        [x, y1, z],
        [x1, y1, z],
        [x, y1, z1],
      ]);
      const slopeFace = face([
        [x, y, z1],
        [x1, y, z],
        [x1, y1, z],
        [x, y1, z1],
      ]);
      const edges =
        seg(iso(x, y1, z), iso(x1, y1, z)) +
        seg(iso(x1, y1, z), iso(x1, y, z)) +
        seg(iso(x, y1, z), iso(x, y1, z1)) +
        seg(iso(x, y, z1), iso(x, y1, z1)) +
        seg(iso(x, y, z1), iso(x1, y, z)) +
        seg(iso(x, y1, z1), iso(x1, y1, z));
      return { left: leftTri, right: '', top: slopeFace, edges };
    }

    if (slope === '-x') {
      const slopeVisible = w > h + EPS;
      const rightFace = face([
        [x1, y, z],
        [x1, y1, z],
        [x1, y1, z1],
        [x1, y, z1],
      ]);
      const leftTri = face([
        [x, y1, z],
        [x1, y1, z],
        [x1, y1, z1],
      ]);
      const slopeFace = slopeVisible
        ? face([
            [x, y, z],
            [x, y1, z],
            [x1, y1, z1],
            [x1, y, z1],
          ])
        : '';
      const edges =
        seg(iso(x, y1, z), iso(x1, y1, z)) +
        seg(iso(x1, y1, z), iso(x1, y, z)) +
        seg(iso(x1, y1, z), iso(x1, y1, z1)) +
        seg(iso(x1, y, z), iso(x1, y, z1)) +
        seg(iso(x1, y, z1), iso(x1, y1, z1)) +
        (slopeVisible ? seg(iso(x, y, z), iso(x1, y, z1)) + seg(iso(x, y1, z), iso(x1, y1, z1)) : '');
      return { left: leftTri, right: rightFace, top: slopeFace, edges };
    }

    throw new RangeError(`Unsupported wedge slope "${slope}". Use "+y", "-y", "+x", or "-x".`);
  }

  /**
   * 3D poly-line route with optional rounded screen-space fillets and terminal arrows.
   */
  function route(points3D, { radius = 0, arrowEnd = false, arrowStart = false, arrowSize = 6 } = {}) {
    if (!Array.isArray(points3D) || points3D.length < 2) {
      throw new RangeError('route() requires at least 2 3D points');
    }
    const pts = points3D.map(([x, y, z]) => iso(x, y, z));

    const arrowheadAt = (tip, from) => {
      const dx = tip[0] - from[0];
      const dy = tip[1] - from[1];
      const len = Math.hypot(dx, dy);
      if (len < EPS) return '';
      const ux = dx / len;
      const uy = dy / len;
      const nx = -uy;
      const ny = ux;
      const baseX = tip[0] - ux * arrowSize;
      const baseY = tip[1] - uy * arrowSize;
      const half = arrowSize * 0.42;
      return pathOf([
        tip,
        [baseX + nx * half, baseY + ny * half],
        [baseX - nx * half, baseY - ny * half],
      ]);
    };

    const cmds = [`M${fmtPt(pts[0])}`];
    if (radius > 0 && pts.length > 2) {
      for (let i = 1; i < pts.length - 1; i++) {
        const prev = pts[i - 1];
        const curr = pts[i];
        const next = pts[i + 1];
        const dIn = Math.hypot(curr[0] - prev[0], curr[1] - prev[1]);
        const dOut = Math.hypot(next[0] - curr[0], next[1] - curr[1]);
        const r = Math.min(radius, dIn * 0.45, dOut * 0.45);
        if (r > 0.5) {
          const tIn = [curr[0] - ((curr[0] - prev[0]) / dIn) * r, curr[1] - ((curr[1] - prev[1]) / dIn) * r];
          const tOut = [curr[0] + ((next[0] - curr[0]) / dOut) * r, curr[1] + ((next[1] - curr[1]) / dOut) * r];
          cmds.push(`L${fmtPt(tIn)}`, `Q${fmtPt(curr)} ${fmtPt(tOut)}`);
        } else {
          cmds.push(`L${fmtPt(curr)}`);
        }
      }
      cmds.push(`L${fmtPt(pts[pts.length - 1])}`);
    } else {
      for (let i = 1; i < pts.length; i++) {
        cmds.push(`L${fmtPt(pts[i])}`);
      }
    }

    const arrows =
      (arrowEnd ? arrowheadAt(pts[pts.length - 1], pts[pts.length - 2]) : '') +
      (arrowStart ? arrowheadAt(pts[0], pts[1]) : '');

    return { path: cmds.join(''), arrows };
  }

  /**
   * CAD dimension callout between two world points offset along an isometric axis.
   */
  function dimension(
    p1,
    p2,
    { offset = 14, dir = '+y', label = '', extGap = 3, extOvershoot = 3, tick = 4 } = {},
  ) {
    const dirVec = {
      '+x': [1, 0, 0],
      '-x': [-1, 0, 0],
      '+y': [0, 1, 0],
      '-y': [0, -1, 0],
      '+z': [0, 0, 1],
      '-z': [0, 0, -1],
    }[dir];
    if (!dirVec) {
      throw new RangeError(`Unsupported dimension dir "${dir}"`);
    }

    const addScaled = ([px, py, pz], [vx, vy, vz], s) => [px + vx * s, py + vy * s, pz + vz * s];
    const s1 = iso(...addScaled(p1, dirVec, extGap));
    const s2 = iso(...addScaled(p2, dirVec, extGap));
    const e1 = iso(...addScaled(p1, dirVec, offset + extOvershoot));
    const e2 = iso(...addScaled(p2, dirVec, offset + extOvershoot));
    const d1 = iso(...addScaled(p1, dirVec, offset));
    const d2 = iso(...addScaled(p2, dirVec, offset));

    // Architectural tick slashes perpendicular to the screen dimension line.
    const dx = d2[0] - d1[0];
    const dy = d2[1] - d1[1];
    const len = Math.hypot(dx, dy) || 1;
    const tx = ((-dy / len) + dx / len) * (tick * 0.5);
    const ty = (dx / len + dy / len) * (tick * 0.5);

    const ticks =
      seg([d1[0] - tx, d1[1] - ty], [d1[0] + tx, d1[1] + ty]) +
      seg([d2[0] - tx, d2[1] - ty], [d2[0] + tx, d2[1] + ty]);

    const path = seg(s1, e1) + seg(s2, e2) + seg(d1, d2) + ticks;
    let angleDeg = (Math.atan2(dy, dx) * 180) / Math.PI;
    if (angleDeg > 90) angleDeg -= 180;
    else if (angleDeg < -90) angleDeg += 180;

    // Push label outward away from the measured edge along screen normal.
    const refMid = [(s1[0] + s2[0]) / 2, (s1[1] + s2[1]) / 2];
    const dimMid = [(d1[0] + d2[0]) / 2, (d1[1] + d2[1]) / 2];
    let nx = -dy / len;
    let ny = dx / len;
    if (dot2(nx, ny, dimMid[0] - refMid[0], dimMid[1] - refMid[1]) < 0) {
      nx = -nx;
      ny = -ny;
    }
    const labelOffset = 11;
    const lx = round(dimMid[0] + nx * labelOffset);
    const ly = round(dimMid[1] + ny * labelOffset);

    const svg = label
      ? `<g class="dim-group"><path class="dimension" d="${path}"/><text class="dim-text" x="${lx}" y="${ly}" text-anchor="middle" dominant-baseline="central" transform="rotate(${round(angleDeg)} ${lx} ${ly})">${escapeXml(label)}</text></g>`
      : `<path class="dimension" d="${path}"/>`;

    return {
      path,
      textPos: [lx, ly],
      svg,
    };
  }

  /**
   * Generate parallel section-cut hatch lines across a projected quad/polygon corners list.
   */
  function hatch(corners, { spacing = 5, angleDeg = 45 } = {}) {
    const pts = corners.map(([x, y, z]) => iso(x, y, z));
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const [px, py] of pts) {
      if (px < minX) minX = px;
      if (px > maxX) maxX = px;
      if (py < minY) minY = py;
      if (py > maxY) maxY = py;
    }

    const theta = (angleDeg * Math.PI) / 180;
    const dir = [Math.cos(theta), Math.sin(theta)];
    const norm = [-dir[1], dir[0]];
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const span = Math.hypot(maxX - minX, maxY - minY);

    const lines = [];
    for (let t = -span; t <= span; t += spacing) {
      const ox0 = cx + norm[0] * t;
      const oy0 = cy + norm[1] * t;
      // Intersect infinite line (ox0 + s * dir) with convex/concave polygon.
      const ts = [];
      for (let i = 0; i < pts.length; i++) {
        const p = pts[i];
        const q = pts[(i + 1) % pts.length];
        const ex = q[0] - p[0];
        const ey = q[1] - p[1];
        const denom = cross2(dir[0], dir[1], ex, ey);
        if (Math.abs(denom) <= 1e-9) continue;
        const dxp = p[0] - ox0;
        const dyp = p[1] - oy0;
        const sLine = cross2(dxp, dyp, ex, ey) / denom;
        const uEdge = cross2(dxp, dyp, dir[0], dir[1]) / denom;
        if (uEdge >= -1e-9 && uEdge <= 1 + 1e-9) {
          ts.push(sLine);
        }
      }
      ts.sort((a, b) => a - b);
      for (let k = 0; k + 1 < ts.length; k += 2) {
        if (ts[k + 1] - ts[k] > 0.4) {
          lines.push(
            seg([ox0 + dir[0] * ts[k], oy0 + dir[1] * ts[k]], [ox0 + dir[0] * ts[k + 1], oy0 + dir[1] * ts[k + 1]]),
          );
        }
      }
    }
    return lines.join('');
  }

  /**
   * Generate exploded-view alignment guides between pairs of 3D world points.
   */
  const explodeGuides = (pairs) =>
    pairs.map(([from3, to3]) => seg(iso(...from3), iso(...to3))).join('');

  /**
   * Affine SVG matrix(a b c d e f) laying 2D elements flat onto a face.
   */
  function onPlane(plane, [x, y, z]) {
    const o = iso(x, y, z);
    const axes = {
      top: [iso(x + 1, y, z), iso(x, y + 1, z)],
      left: [iso(x + 1, y, z), iso(x, y, z - 1)],
      right: [iso(x, y - 1, z), iso(x, y, z - 1)],
    }[plane];
    if (!axes) {
      throw new RangeError(`Unsupported plane "${plane}". Use "top", "left", or "right".`);
    }
    const [along, down] = axes;
    const mat = [along[0] - o[0], along[1] - o[1], down[0] - o[0], down[1] - o[1]].map(
      (v) => Math.round(v * 1e4) / 1e4,
    );
    return `matrix(${mat.join(' ')} ${round(o[0])} ${round(o[1])})`;
  }

  return {
    iso,
    shift,
    pathOf,
    seg,
    face,
    quad,
    outline,
    projectedEllipse,
    ring,
    slab,
    cylinder,
    openBox,
    cutawayParts,
    rising,
    extrude,
    wedge,
    route,
    dimension,
    hatch,
    explodeGuides,
    onPlane,
  };
}

// ---------------------------------------------------------------------------
// Collision-free callout layout engine
// ---------------------------------------------------------------------------

function escapeXml(text) {
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/**
 * Compute non-overlapping label placements and SVG markup for external callouts.
 *
 * - `mode: 'top'` lays labels across a header row above `contentBounds.minY` with clean elbows.
 * - `mode: 'right' | 'left'` lays labels down a side column for exploded stacks.
 */
export function layoutCallouts(
  callouts,
  {
    mode = 'top',
    frameWidth = 560,
    contentBounds = null,
    rowY = 14,
    elbowY = null,
    columnX = null,
    fontSize = 11,
    gap = 14,
    pad = 12,
  } = {},
) {
  if (!callouts || callouts.length === 0) {
    return { svg: '', bounds: { minX: 0, maxX: frameWidth, minY: 0, maxY: 0 }, items: [] };
  }

  const estimateW = (c) => {
    const chars = Math.max(String(c.name || '').length, String(c.value || '').length);
    return Math.ceil(chars * fontSize * 0.62) + 8;
  };

  if (mode === 'top') {
    const midFrame = frameWidth / 2;
    const baseRowY = rowY;
    const bendY = elbowY ?? baseRowY + 26;

    // Sort by anchor X so horizontal de-overlapping preserves leader crossing-free order.
    const nodes = callouts.map((c, idx) => {
      const [ax, ay] = c.anchor;
      const side = c.side || (ax > midFrame ? 'end' : 'start');
      const w = estimateW(c);
      return { ...c, idx, ax, ay, side, width: w, x0: ax, x1: ax };
    });

    nodes.sort((a, b) => a.ax - b.ax);

    const spanOf = (n, centerX) => {
      const offset = 8;
      if (n.side === 'end') {
        const tx = centerX - offset;
        return [tx - n.width, centerX + 4, tx];
      }
      const tx = centerX + offset;
      return [centerX - 4, tx + n.width, tx];
    };

    // Place initial slots and greedily resolve overlaps left-to-right.
    let prevMaxX = pad - gap;
    const placed = nodes.map((n) => {
      let cx = n.ax;
      let [lo, hi, tx] = spanOf(n, cx);
      if (lo < prevMaxX + gap) {
        cx += prevMaxX + gap - lo;
        [lo, hi, tx] = spanOf(n, cx);
      }
      prevMaxX = hi;
      return { ...n, cx, lo, hi, tx };
    });

    // Pull group back inside right margin if it overflowed frameWidth - pad.
    const overflowR = prevMaxX - (frameWidth - pad);
    if (overflowR > 0) {
      let minShift = overflowR;
      for (let i = placed.length - 1; i >= 0; i--) {
        placed[i].cx -= minShift;
        placed[i].lo -= minShift;
        placed[i].hi -= minShift;
        placed[i].tx -= minShift;
      }
      // If left edge pushed past pad, push back rightward up to bounds (and expand maxX if needed).
      if (placed[0].lo < pad) {
        const pushBack = pad - placed[0].lo;
        let cursor = pad - gap;
        for (const p of placed) {
          if (p.lo + pushBack < cursor + gap) {
            const delta = cursor + gap - p.lo;
            p.cx += delta;
            p.lo += delta;
            p.hi += delta;
            p.tx += delta;
          } else {
            p.cx += pushBack;
            p.lo += pushBack;
            p.hi += pushBack;
            p.tx += pushBack;
          }
          cursor = p.hi;
        }
      }
    }

    let minX = Infinity;
    let maxX = -Infinity;
    const svg = placed
      .map((p) => {
        minX = Math.min(minX, p.lo, p.ax - 4);
        maxX = Math.max(maxX, p.hi, p.ax + 4);
        const stemTopY = Math.max(4, baseRowY - Math.round(fontSize * 0.55));
        const leaderPath =
          Math.abs(p.cx - p.ax) <= 1.5
            ? `M${p.ax.toFixed(2)} ${p.ay.toFixed(2)}L${p.ax.toFixed(2)} ${stemTopY.toFixed(2)}`
            : `M${p.ax.toFixed(2)} ${p.ay.toFixed(2)}L${p.ax.toFixed(2)} ${bendY.toFixed(2)}L${p.cx.toFixed(2)} ${bendY.toFixed(2)}L${p.cx.toFixed(2)} ${stemTopY.toFixed(2)}`;
        const nameY = baseRowY;
        const valY = baseRowY + fontSize + 4;
        return (
          `<path class="leader" d="${leaderPath}"/>` +
          `<circle class="anchor" cx="${p.ax.toFixed(2)}" cy="${p.ay.toFixed(2)}" r="2.5"/>` +
          `<text class="callout-name" x="${p.tx.toFixed(2)}" y="${nameY}" text-anchor="${p.side}">${escapeXml(p.name)}</text>` +
          `<text class="callout-value" x="${p.tx.toFixed(2)}" y="${valY}" text-anchor="${p.side}">${escapeXml(p.value)}</text>`
        );
      })
      .join('');

    return {
      svg,
      bounds: { minX, maxX, minY: Math.max(2, baseRowY - fontSize), maxY: bendY + 6 },
      items: placed,
    };
  }

  // Side column mode ('right' or 'left') for exploded vertical stacks.
  const isLeft = mode === 'left';
  const anchorSide = isLeft ? 'end' : 'start';
  const colX = columnX ?? (contentBounds ? (isLeft ? contentBounds.minX - 24 : contentBounds.maxX + 24) : 420);
  const sorted = [...callouts].sort((a, b) => a.anchor[1] - b.anchor[1]);
  const lineH = fontSize * 2 + 12;

  let prevY = -Infinity;
  const placed = sorted.map((c) => {
    const [ax, ay] = c.anchor;
    const y = Math.max(ay, prevY + lineH);
    prevY = y;
    const w = estimateW(c);
    const tx = isLeft ? colX - 8 : colX + 8;
    const lo = isLeft ? tx - w : colX;
    const hi = isLeft ? colX : tx + w;
    return { ...c, ax, ay, y, tx, lo, hi };
  });

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  const svg = placed
    .map((p) => {
      minX = Math.min(minX, p.lo, p.ax - 4);
      maxX = Math.max(maxX, p.hi, p.ax + 4);
      minY = Math.min(minY, p.y - fontSize);
      maxY = Math.max(maxY, p.y + fontSize + 6);
      const leaderPath = `M${p.ax.toFixed(2)} ${p.ay.toFixed(2)}L${colX.toFixed(2)} ${p.y.toFixed(2)}`;
      return (
        `<path class="leader" d="${leaderPath}"/>` +
        `<circle class="anchor" cx="${p.ax.toFixed(2)}" cy="${p.ay.toFixed(2)}" r="2.5"/>` +
        `<text class="callout-name" x="${p.tx.toFixed(2)}" y="${(p.y - 2).toFixed(2)}" text-anchor="${anchorSide}">${escapeXml(p.name)}</text>` +
        `<text class="callout-value" x="${p.tx.toFixed(2)}" y="${(p.y + fontSize + 2).toFixed(2)}" text-anchor="${anchorSide}">${escapeXml(p.value)}</text>`
      );
    })
    .join('');

  return {
    svg,
    bounds: { minX, maxX, minY, maxY },
    items: placed,
  };
}

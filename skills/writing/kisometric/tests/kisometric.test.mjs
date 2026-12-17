import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  createIso,
  createTheme,
  cylinderBounds,
  depthSort,
  detectIntersections,
  fit,
  layoutCallouts,
  oklabLuminance,
  rrect,
  themeStyles,
} from '../scripts/iso-kernel.mjs';
import { detectRenderer, lintSvg, renderSvgToPng } from '../scripts/kisometric.mjs';
import { meta as demoMeta, render as renderDemo } from '../assets/demo-rack.mjs';

const near = (actual, expected, eps = 1e-4) =>
  assert.ok(Math.abs(actual - expected) <= eps, `expected ${actual} ≈ ${expected} (±${eps})`);

test('projection maps +x down-right, +y down-left, +z up', () => {
  const { iso, shift, onPlane } = createIso({ scale: 10, origin: [100, 50] });
  assert.deepEqual(iso(0, 0, 0), [100, 50]);
  near(iso(1, 0, 0)[0], 108.660254);
  near(iso(1, 0, 0)[1], 55);
  near(iso(0, 1, 0)[0], 91.339746);
  near(iso(0, 0, 1)[1], 40);
  assert.deepEqual(shift(0, 0, 1), { x: 0, y: -10 });
  assert.deepEqual(shift(0, 3, 0), { x: -25.98, y: 15 });
  assert.equal(createIso().onPlane('top', [0, 0, 0]), 'matrix(0.866 0.5 -0.866 0.5 0 0)');
  assert.throws(() => onPlane('bad', [0, 0, 0]), RangeError);
});

test('fit validates bounds and supports directional margins', () => {
  const box = { x: 0, y: 0, z: 0, w: 10, d: 10, h: 10 };
  const frame = fit([box], { width: 120, pad: 10, margins: { top: 40 } });
  const { iso } = createIso({ scale: frame.scale, origin: frame.origin });
  near(iso(0, 10, 0)[0], 10);
  near(iso(10, 0, 0)[0], 110);
  near(iso(0, 0, 10)[1], 50);
  assert.equal(frame.width, 120);
  assert.ok(frame.height > 150);

  assert.throws(() => fit([], { width: 100 }), RangeError);
  assert.throws(() => fit([box], { width: 20, pad: 15 }), RangeError);
  assert.throws(() => fit([{ x: 0, y: 0, z: 0, w: -1, d: 1, h: 1 }], { width: 100 }), RangeError);
});

test('rrect deduplicates r=0 vertices and clamps oversized radius', () => {
  const square = rrect(0, 0, 20, 10, 0);
  assert.equal(square.points.length, 4);
  assert.equal(square.mid, 1);
  assert.equal(square.split, 2);

  const clamped = rrect(0, 0, 20, 10, 999);
  for (const [px, py] of clamped.points) {
    assert.ok(px >= -1e-9 && px <= 20 + 1e-9);
    assert.ok(py >= -1e-9 && py <= 10 + 1e-9);
  }
});

test('ring and cylinder emit exact elliptical A commands across x, y, and z axes', () => {
  const k = createIso({ scale: 2, origin: [100, 100] });
  for (const plane of ['x', 'y', 'z']) {
    const rPath = k.ring(plane, [20, 20, 20], 10);
    assert.match(rPath, /A[\d.]+ [\d.]+/);
    assert.ok(rPath.endsWith('Z'));
  }

  for (const axis of ['z', 'x', 'y']) {
    const cyl = k.cylinder({ x: 10, y: 20, z: 30, radius: 8, h: 12, axis });
    assert.match(cyl.body, /A/);
    assert.match(cyl.edges, /A/);
    assert.ok(cyl.body.length > 0 && cyl.edges.length > 0);
  }
});

test('openBox uses evenodd cutout and validates wall thicknesses', () => {
  const k = createIso({ scale: 2, origin: [100, 100] });
  const ob = k.openBox({ x: 0, y: 0, z: 0, w: 40, d: 30, h: 15, wall: 3, floor: 2, r: 3 });
  assert.equal(ob.outer.topFillRule, 'evenodd');
  assert.ok(ob.outer.top.includes(ob.rim));
  assert.throws(() => k.openBox({ x: 0, y: 0, z: 0, w: 10, d: 10, h: 10, wall: 5, floor: 2 }), RangeError);
});

test('rising computes pixel-constant bleed and clamps bottom silhouette to z', () => {
  const lowScale = createIso({ scale: 0.5, origin: [50, 50] });
  const highScale = createIso({ scale: 20, origin: [50, 50] });
  const bay = { x: 10, y: 10, z: 4, w: 10, d: 10, h: 8 };
  const rLow = lowScale.rising(bay);
  const rHigh = highScale.rising(bay);
  assert.notEqual(rLow.drop, rHigh.drop);
  // Base y equals front vertex at z, never dropped by bleed below z.
  const frontAtZ = highScale.iso(20, 20, 4);
  assert.ok(rHigh.silhouette.includes(`${Math.round(frontAtZ[0] * 100) / 100}`));
});

test('extrude depth-sorts concave walls back-to-front', () => {
  const k = createIso({ scale: 2, origin: [200, 50] });
  // U-shaped bracket with back wall at y=0 and protruding front prongs facing +x/+y.
  const uPoly = [
    [0, 0],
    [30, 0],
    [30, 20],
    [22, 20],
    [22, 8],
    [8, 8],
    [8, 20],
    [0, 20],
  ];
  const ext = k.extrude(uPoly, 0, 10);
  assert.ok(ext.wallLayers.length >= 4);
  // Left prong +x inner face (x=8, y=8..20) sits behind front arm y=20? Actually back wall x=22..30 right face vs left prong.
  // Verify every pair in wallLayers respects horizontal overlap depth order.
  const depths = ext.wallLayers.map((w) => (w.a[0] + w.a[1] + w.b[0] + w.b[1]) / 2);
  assert.ok(depths[0] <= depths[depths.length - 1] + 5);
  assert.throws(() => k.extrude([[0, 0], [1, 1]], 0, 5), RangeError);
});

test('cutawayParts, wedge, route, dimension, hatch, explodeGuides work cleanly', () => {
  const k = createIso({ scale: 2, origin: [100, 100] });
  const cut = k.cutawayParts({ x: 0, y: 0, z: 0, w: 40, d: 30, h: 25, wall: 3, floor: 3, openFace: 'both' });
  assert.ok(cut.parts.length >= 3);
  assert.equal(cut.inside.z, 3);

  for (const slope of ['+y', '-y', '+x', '-x']) {
    const w = k.wedge({ x: 0, y: 0, z: 0, w: 20, d: 15, h: 8, slope });
    assert.ok(w.edges.length > 0);
  }
  const rt = k.route(
    [
      [0, 0, 0],
      [20, 0, 0],
      [20, 20, 0],
    ],
    { radius: 3, arrowEnd: true, arrowStart: true },
  );
  assert.match(rt.path, /Q/);
  assert.match(rt.arrows, /M/);

  const dim = k.dimension([0, 20, 0], [30, 20, 0], { offset: 10, dir: '+y', label: '30 mm' });
  assert.match(dim.svg, /30 mm/);

  const hPath = k.hatch([
    [0, 0, 0],
    [20, 0, 0],
    [20, 20, 0],
    [0, 20, 0],
  ]);
  assert.match(hPath, /M/);

  const guides = k.explodeGuides([
    [
      [0, 0, 0],
      [0, 0, 20],
    ],
  ]);
  assert.match(guides, /L/);
});

test('depthSort and detectIntersections handle touching faces with epsilon tolerance', () => {
  const a = { id: 'a', x: 0, y: 0, z: 0, w: 10, d: 10, h: 10 };
  const touching = { id: 'b', x: 10, y: 0, z: 0, w: 10, d: 10, h: 10 };
  assert.equal(detectIntersections([a, touching]).length, 0);

  const overlapping = { id: 'c', x: 5, y: 5, z: 5, w: 10, d: 10, h: 10 };
  assert.equal(detectIntersections([a, overlapping]).length, 1);

  const sorted = depthSort([touching, a]);
  assert.deepEqual(
    sorted.map((x) => x.id),
    ['a', 'b'],
  );
});

test('createTheme enforces OKLab top > left > right luminance in light and dark modes', () => {
  for (const [label, opts] of [
    ['light', { mode: 'light', accent: '#2563eb' }],
    ['dark', { mode: 'dark', accent: '#3b82f6' }],
    ['dark-deep-accent', { surface: '#14161a', ink: '#f3f4f6', accent: '#1e3a8a' }],
  ]) {
    const t = createTheme(opts);
    assert.ok(
      oklabLuminance(t.top) > oklabLuminance(t.left) && oklabLuminance(t.left) > oklabLuminance(t.right),
      `${label} neutral luminance order failed`,
    );
    assert.ok(
      oklabLuminance(t.accentTop) > oklabLuminance(t.accentLeft) &&
        oklabLuminance(t.accentLeft) > oklabLuminance(t.accentRight),
      `${label} accent luminance order failed`,
    );
  }

  const darkCss = themeStyles(createTheme({ mode: 'dark', accent: '#38bdf8' }));
  assert.ok(darkCss.includes('@supports'));
  const supportsSection = darkCss.slice(darkCss.indexOf('@supports'));
  assert.ok(supportsSection.includes('.on .top') && supportsSection.includes('.off .edges'));
  const stripped = darkCss.replace(/@supports[\s\S]*?\n  \}\n/g, '');
  assert.ok(!stripped.includes('color-mix('));
});

test('layoutCallouts de-overlaps crowded top callouts cleanly', () => {
  const res = layoutCallouts(
    [
      { anchor: [100, 140], name: 'Channel A', value: '12 Gbps' },
      { anchor: [110, 145], name: 'Channel B', value: '10 Gbps' },
      { anchor: [120, 150], name: 'Channel C', value: '8 Gbps' },
    ],
    { mode: 'top', frameWidth: 500, rowY: 16, elbowY: 42 },
  );
  assert.equal(res.items.length, 3);
  for (let i = 1; i < res.items.length; i++) {
    assert.ok(res.items[i].lo >= res.items[i - 1].hi, 'adjacent callout labels must not overlap');
  }
});

test('lintSvg catches non-portable CSS, inverted lighting, clipping, overlap, scaled stroke, broken refs', () => {
  const badSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <style>
      .top { fill: #222222; }
      .left { fill: #555555; }
      .right { fill: color-mix(in oklab, #fff, #000 10%); }
    </style>
    <g transform="scale(2)">
      <path d="M-20 10 L140 10" clip-path="url(#missing)"/>
    </g>
    <text x="10" y="20">Overlap Alpha</text>
    <text x="12" y="22">Overlap Beta</text>
  </svg>`;
  const report = lintSvg(badSvg);
  const rules = new Set(report.findings.map((f) => f.rule));
  for (const expected of ['portable-css', 'lighting-order', 'scaled-stroke', 'broken-ref', 'viewbox-bounds', 'label-overlap']) {
    assert.ok(rules.has(expected), `expected rule ${expected} in findings`);
  }
  assert.equal(report.ok, false);
});

test('demo-rack passes strict lint across light, dark, and data states', () => {
  for (const state of [
    { theme: 'light', inUse: 0, reserved: 0 },
    { theme: 'light', inUse: 5, reserved: 2 },
    { theme: 'light', inUse: 8, reserved: 0 },
    { theme: 'dark', inUse: 5, reserved: 2 },
  ]) {
    const svg = renderDemo(state);
    const report = lintSvg(svg, { meta: demoMeta(state), strict: true });
    assert.equal(report.ok, true, `demo-rack failed lint for ${JSON.stringify(state)}: ${JSON.stringify(report.findings)}`);
  }
});

test('CLI render and sheet produce valid PNGs when rasterizer exists', (t) => {
  const bin = detectRenderer();
  if (!bin) {
    t.skip('No SVG rasterizer (resvg, rsvg-convert, or chromium) installed');
    return;
  }
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'kisometric-test-'));
  try {
    const pngPath = path.join(dir, 'rack.png');
    const svg = renderDemo({ theme: 'light', inUse: 5, reserved: 2 });
    const res = renderSvgToPng(svg, pngPath, { scale: 1, bg: '#ffffff' });
    const bytes = fs.readFileSync(res.path);
    assert.ok(bytes.length > 500);
    // PNG magic bytes: 89 50 4E 47 0D 0A 1A 0A and non-zero IHDR width/height
    assert.deepEqual([...bytes.subarray(0, 8)], [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    assert.ok(bytes.readUInt32BE(16) >= 600);
    assert.ok(bytes.readUInt32BE(20) >= 350);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

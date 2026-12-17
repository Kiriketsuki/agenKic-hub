/**
 * Showcase clean-room scene for kisometric:
 * modular storage appliance + horizontal blower + angled console + concave L-bracket + volume stack.
 *
 * Exports `render(state)` and `meta(state)`, and writes SVG to stdout when run directly.
 */

import path from 'node:path';
import { pathToFileURL } from 'node:url';
import {
  createIso,
  createTheme,
  cylinderBounds,
  depthSort,
  fit,
  layoutCallouts,
  renderExtrude,
  renderSolid,
  themeStyles,
} from '../scripts/iso-kernel.mjs';

const CHASSIS = { id: 'chassis', x: 0, y: 0, z: 0, w: 150, d: 100, h: 24, r: 4, allowIntersection: true };
const CONSOLE_WEDGE = { id: 'console-bezel', x: 0, y: 100, z: 0, w: 42, d: 12, h: 10 };
const BLOWER = { id: 'blower', x: 150, y: 74, z: 12, radius: 9, h: 16, axis: 'x' };
const MANIFOLD_POLY = [
  [158, 6],
  [182, 6],
  [182, 16],
  [168, 16],
  [168, 38],
  [158, 38],
];
const MANIFOLD_PARTS = [
  { id: 'manifold-back', x: 158, y: 6, z: 0, w: 24, d: 10, h: 14 },
  { id: 'manifold-arm', x: 158, y: 16, z: 0, w: 10, d: 22, h: 14 },
];
const DISKS = [0, 1, 2].map((idx) => ({
  id: `volume-${idx}`,
  x: 214,
  y: 26,
  z: idx * 12,
  radius: 17,
  h: 9,
  axis: 'z',
}));

function buildSceneData({ inUse = 5, reserved = 2, theme: mode = 'light', accent = '#2563eb' } = {}) {
  const safeUse = Math.max(0, Math.min(8, Math.trunc(inUse)));
  const safeRsv = Math.max(0, Math.min(8 - safeUse, Math.trunc(reserved)));

  const wall = 5;
  const floor = 4;
  const innerZ = floor;

  const drives = Array.from({ length: 8 }, (_, i) => ({
    id: `bay-${i}`,
    i,
    state: i < safeUse ? 'on' : i < safeUse + safeRsv ? 'partial' : 'off',
    x: 11 + (i % 4) * 32.5,
    y: 11 + Math.floor(i / 4) * 42,
    z: innerZ,
    w: 28,
    d: 36,
    h: 14,
  }));

  // Anchor box covering bottom dimension overhang so frame includes it cleanly.
  const dimAnchor = { id: 'dim-anchor', x: 0, y: 124, z: 0, w: 150, d: 1, h: 1, allowIntersection: true };

  const allFitBoxes = [CHASSIS, CONSOLE_WEDGE, BLOWER, ...MANIFOLD_PARTS, ...DISKS, dimAnchor];
  const labelMarginTop = 58;
  const frame = fit(allFitBoxes, {
    width: 640,
    pad: 18,
    margins: { top: labelMarginTop, bottom: 16, right: 12, left: 12 },
  });

  const k = createIso({ scale: frame.scale, origin: frame.origin });
  const theme = createTheme({ mode, accent });

  const sunkFactor = { on: 0, partial: 0.5, off: 1 };
  const sortedDrives = depthSort(drives);
  const frontDrive = sortedDrives.find((d) => d.i === 4);
  const frontDriveTop = frontDrive.z + frontDrive.h * (1 - sunkFactor[frontDrive.state]);

  const callouts = layoutCallouts(
    [
      {
        anchor: k.iso(frontDrive.x + 14, frontDrive.y + 18, frontDriveTop),
        side: 'end',
        name: 'NVMe Bays',
        value: `${safeUse} active, ${safeRsv} rsv`,
      },
      {
        anchor: k.iso(163, 27, 14),
        side: 'start',
        name: 'Heatsink Bus',
        value: 'L-extrude',
      },
      {
        anchor: k.iso(214, 26, 33),
        side: 'end',
        name: 'Volume Pool',
        value: '3x Z-cyl',
      },
    ],
    {
      mode: 'top',
      frameWidth: frame.width,
      contentBounds: frame.contentBounds,
      rowY: 16,
      elbowY: 42,
    },
  );

  const width = Math.max(frame.width, Math.ceil(callouts.bounds.maxX + 14));
  const minX = Math.min(0, Math.floor(callouts.bounds.minX - 10));
  const viewBoxW = width - minX;

  return {
    safeUse,
    safeRsv,
    drives: sortedDrives,
    allBoxes: [...MANIFOLD_PARTS, CONSOLE_WEDGE, cylinderBounds(BLOWER), ...DISKS.map(cylinderBounds), CHASSIS, ...sortedDrives],
    frame: { ...frame, minX, width: viewBoxW },
    k,
    theme,
    sunkFactor,
    callouts,
  };
}

/** Return structural bounds and scale metadata for `kisometric lint`. */
export function meta(state = {}) {
  const scene = buildSceneData(state);
  return {
    scale: scene.frame.scale,
    boxes: scene.allBoxes,
  };
}

/** Render the modular rack scene as a standalone portable SVG string. */
export function render(state = {}) {
  const { safeUse, drives, frame, k, theme, sunkFactor, callouts } = buildSceneData(state);

  const box = k.openBox({ ...CHASSIS, wall: 5, floor: 4 });
  const blower = k.cylinder(BLOWER);
  const blowerGrille = k.ring('x', [BLOWER.x + BLOWER.h, BLOWER.y, BLOWER.z], 4.6);
  const consoleFaces = k.wedge({ ...CONSOLE_WEDGE, slope: '+y' });
  const manifold = k.extrude(MANIFOLD_POLY, 0, 14);
  const busRoute = k.route(
    [
      [150, 50, 3],
      [182, 50, 3],
      [182, 26, 3],
      [192, 26, 3],
    ],
    { radius: 4, arrowEnd: true, arrowSize: 8 },
  );

  // Depth-sort external assemblies cleanly around chassis.
  const externalObjects = depthSort(
    [
      { kind: 'chassis', ...CHASSIS },
      { kind: 'console', ...CONSOLE_WEDGE },
      { kind: 'blower', ...cylinderBounds(BLOWER) },
      { kind: 'manifold', x: 158, y: 6, z: 0, w: 24, d: 32, h: 14 },
      ...DISKS.map((d, idx) => ({ kind: 'disk', disk: d, ...cylinderBounds(d), idx })),
    ],
    (item) => item,
  );

  const vents = Array.from({ length: 12 }, (_, idx) => 70 + idx * 5.2)
    .map((vx) => k.seg(k.iso(vx, CHASSIS.d, 7), k.iso(vx, CHASSIS.d, 17)))
    .join('');
  const chassisEtch =
    vents +
    k.face([
      [18, CHASSIS.d, 17],
      [44, CHASSIS.d, 17],
      [44, CHASSIS.d, 8],
      [18, CHASSIS.d, 8],
    ]) +
    k.face([
      [CHASSIS.w, 12, 17],
      [CHASSIS.w, 42, 17],
      [CHASSIS.w, 42, 8],
      [CHASSIS.w, 12, 8],
    ]);

  const statusLed = k.face([
    [9, CHASSIS.d, 14],
    [13, CHASSIS.d, 14],
    [13, CHASSIS.d, 10],
    [9, CHASSIS.d, 10],
  ]);

  const driveClipDefs = drives
    .map((d) => `<clipPath id="bay-${d.i}"><path d="${k.rising(d).silhouette}"/></clipPath>`)
    .join('\n  ');

  const renderDrive = (bay) => {
    const r = k.rising(bay);
    const factor = sunkFactor[bay.state];
    const body =
      factor < 1
        ? renderSolid(r, { extra: `<path class="etch" d="${k.quad(bay.x + 4, bay.y + 4, bay.w - 8, 5, bay.z + bay.h)}"/>` })
        : `<path class="top" d="${r.top}"/><path class="edges" d="${r.top}"/>`;
    return `
    <g class="${bay.state}">
      <g clip-path="url(#bay-${bay.i})">
        <g transform="translate(0 ${r.drop * factor})">${body}</g>
      </g>
      <path class="edges" d="${r.base}"/>
    </g>`;
  };

  const renderExternal = (obj) => {
    if (obj.kind === 'chassis') {
      return `
      ${renderSolid(box.outer)}
      <path class="etch" d="${chassisEtch}"/>
      <path class="${safeUse > 0 ? 'light-on' : 'light-off'}" d="${statusLed}"/>
      <g clip-path="url(#cavity)">
        <path class="right" d="${box.innerRight}"/>
        <path class="left" d="${box.innerLeft}"/>
        <path class="left" d="${box.floor}"/>
        <path class="edges" d="${box.innerEdges}"/>
        ${drives.map(renderDrive).join('')}
      </g>
      <path class="rim" d="${box.rim}"/>`;
    }
    if (obj.kind === 'console') {
      return renderSolid(consoleFaces, {
        extra: `<path class="etch" d="${k.face([
          [8, 102, 8.3],
          [34, 102, 8.3],
          [34, 109, 2.5],
          [8, 109, 2.5],
        ])}"/>`,
      });
    }
    if (obj.kind === 'blower') {
      return renderSolid(blower, {
        undercoatClass: blower.undercoatClass,
        extra: `<path class="etch" d="${blowerGrille}"/>`,
      });
    }
    if (obj.kind === 'manifold') {
      return renderExtrude(manifold);
    }
    if (obj.kind === 'disk') {
      const topEtch = obj.idx === 2 ? `<path class="etch" d="${k.ring('z', [obj.disk.x, obj.disk.y, obj.disk.z + obj.disk.h], 10)}"/>` : '';
      return renderSolid(k.cylinder(obj.disk), { undercoatClass: 'left', extra: topEtch });
    }
    return '';
  };

  const chassisWidthDim = k.dimension([0, CHASSIS.d, 0], [CHASSIS.w, CHASSIS.d, 0], {
    offset: 16,
    dir: '+y',
    label: '150 mm',
  });

  return `<svg xmlns="http://www.w3.org/2000/svg" class="iso" viewBox="${frame.minX} 0 ${frame.width} ${frame.height}" width="${frame.width}" height="${frame.height}">
${themeStyles(theme)}
<defs>
  <clipPath id="cavity"><path d="${box.rim}"/></clipPath>
  ${driveClipDefs}
</defs>
<path class="route" d="${busRoute.path}"/>
<path class="arrow" d="${busRoute.arrows}"/>
${externalObjects.map(renderExternal).join('')}
${chassisWidthDim.svg}
${callouts.svg}
</svg>
`;
}

const isEntry =
  process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);

if (isEntry) {
  const [inUse = '5', reserved = '2', theme = 'light'] = process.argv.slice(2);
  process.stdout.write(render({ inUse: Number(inUse), reserved: Number(reserved), theme }));
}

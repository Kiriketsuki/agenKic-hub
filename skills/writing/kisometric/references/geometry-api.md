# Geometry API

All helpers live in `scripts/iso-kernel.mjs` as zero-dependency ES module exports. Copy `iso-kernel.mjs` into target web or CLI projects when distributing self-contained diagrams.

## Framing and validation

- **`fit(boxes, { width, pad = 16, margins = { top, right, bottom, left } })`** computes uniform `{ scale, origin, width, height, contentBounds }`. Validates finite positive extents and accepts both box specs and `{ x, y, z, radius, h, axis }` cylinder specs.
- **`cylinderBounds(spec)`** converts an `'x'`, `'y'`, or `'z'` cylinder into its axis-aligned `Box` for `fit()` and `depthSort()`.
- **`depthSort(items, boxOf, { eps = 1e-6 })`** orders non-overlapping 3D boxes back-to-front with an epsilon guard on shared boundary faces.
- **`detectIntersections(items, boxOf, { eps = 1e-6 })`** returns overlapping solid pairs so geometry defects fail early.

## Solids and architectural primitives

Create a bound projector via `const k = createIso({ scale, origin, precision })`.

| Helper | Returns | Notes |
|---|---|---|
| `slab(box, { frontEdge })` | `{ body, left, right, top, edges }` | Deduplicates `r=0` vertices, clamps oversized `r`, and supplies `body` undercoat to eliminate center seam gaps. |
| `cylinder({ x, y, z, radius, h, axis })` | `{ body, left, right, top, edges, undercoatClass }` | Uses exact projected 2x2 ellipse eigendecomposition and SVG `A` elliptical arcs across `'z'`, `'x'`, and `'y'` axes. |
| `openBox({ x, y, z, w, d, h, wall, floor, r })` | `{ outer, rim, innerRight, innerLeft, floor, innerEdges, inside }` | Cuts the cavity out of `outer.top` with `topFillRule: 'evenodd'` and preserves rounded outer corners. |
| `cutawayParts({ ...box, wall, floor, roof, openFace })` | `{ parts, inside }` | Decomposes `'left'`, `'right'`, or `'both'` open enclosures into pre-sorted non-overlapping wall slabs. |
| `rising(box, { strokeWidth })` | `{ ...slab, base, silhouette, drop }` | Computes clip bleed from pixel stroke width divided by scale, clamping bottom edges at `z` to prevent slot bleed. |
| `extrude(points, z, h)` | `{ wallLayers, left, right, edges, top }` | Computes outward winding normals and depth-sorts visible vertical walls back-to-front for concave polygons. |
| `wedge({ ...box, slope })` | `{ left, right, top, edges }` | Builds sloped consoles and bezels along `'+y'`, `'-y'`, `'+x'`, or `'-x'`. |

Use `renderSolid(faces, opts)` to emit `slab`, `cylinder`, `openBox.outer`, `rising`, and `wedge` SVG paths in seam-free order. Use `renderExtrude(ext, opts)` to emit `wallLayers` in back-to-front painter order before `top`.

## Details, conduits, dimensions, and labels

- **`ring(plane, [x, y, z], radius)`** draws an exact 2-arc closed ellipse on `'x'`, `'y'`, or `'z'` planes.
- **`route(points3D, { radius, arrowEnd, arrowStart, arrowSize })`** builds orthogonal 3D paths with optional screen corner fillets (`Q`) and directional terminal arrowheads.
- **`dimension(p1, p2, { offset, dir, label, extGap, extOvershoot, tick })`** produces witness extension lines, diagonal ticks, and parallel-rotated measurement labels offset outward along screen normal.
- **`hatch(corners, { spacing = 5, angleDeg = 45 })`** computes parallel clipped cut-plane lines across any projected polygon.
- **`explodeGuides(pairs)`** emits dashed alignment guides between `[from3D, to3D]` pairs.
- **`layoutCallouts(callouts, opts)`** prevents overlapping annotations in `'top'` rows (with elbow stems) or `'left'` / `'right'` columns for vertical exploded stacks.
- **`onPlane(plane, [x, y, z])`** returns an SVG `matrix(a b c d e f)` flattening 2D text or artwork onto `'top'`, `'left'`, or `'right'` planes.

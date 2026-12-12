---
name: threejs-webgl2-rendering
description: "Build or audit realistic Three.js and WebGL2 browser scenes using offline-baked lighting, 6-direction ambient-cube probes, box-projected octahedral reflections, specular AA, PCSS soft shadows, temporal AA, pixel-capped presets, WebGL context-loss recovery, and a ?qa inspection hook. Avoids brute-force real-time path tracing."
user-invocable: true
argument-hint: "[build | audit | bake | shaders | qa] [scene or renderer target]"
license: "MIT"
---

# Three.js and WebGL2 Realistic Rendering

Deliver high visual fidelity at stable browser frame rates by spending GPU time where eyes notice detail. Never try to brute-force real-time path tracing or multi-bounce global illumination inside a browser tab. Bake static multi-bounce lighting offline, keep WebGL2 shaders lean, and spend your frame budget on soft shadows, reflections, temporal anti-aliasing, materials, and resilience.

## Core principles

1. **Bake static multi-bounce lighting offline.** Split lightmaps into separate skylight and indirect bounce layers. Pack directional light slope into alpha so normal maps still catch relief.
2. **Ground dynamic objects cheaply.** Sample a coarse 3D ambient-cube probe grid and add baked per-prop contact AO instead of tracing dynamic GI.
3. **Control specular aliasing.** Widen roughness from screen-space normal variance. Layer physical clear-coat IOR, and break texture repetition with triangular-lattice tiling.
4. **Scale work to the viewport.** Cap rendered pixel count per quality preset. Run AO and volumetrics at reduced scale, and drop idle views to ~12 fps.
5. **Ship resilient browser code.** Recover cleanly from `webglcontextlost`, default touch devices to safe limits, and expose a `?qa` hook for automated checks.

## When NOT to overbuild

Before adding baked atlases, multi-pass post-processing, or custom pipelines, confirm that the scene fits this architecture.

- **Dynamic or user-edited geometry**: Live CAD viewers, scene editors, and streaming worlds move geometry continuously. Skip multi-dozen-MB lightmap atlases and dense indoor probe grids there. Keep sparse probes or analytic hemisphere fill alongside specular AA, quality presets, context-loss recovery, and `?qa` checks.
- **Technical and operational 3D viewers**: Skip stylized camera post-FX such as distortion, chromatic aberration, lens dirt, or film grain. Keep those effects off unless requested.
- **Touch devices and integrated GPUs**: Default touch viewports (`pointer: coarse`) to `low`, and cap rendered pixels and texture size. Disable planar mirrored reflections on `low`, and avoid relying on desktop VRAM headroom or float blending everywhere.
- **Idle or paused animation cadence**: Drop `requestAnimationFrame` work to ~12 fps once controls settle or when the user pauses the view. Render zero frames when `document.hidden` turns true so laptop tabs save power.

## Phase 1. Offline lighting and dynamic probes

Load [reference/lighting-and-probes.md](reference/lighting-and-probes.md) for baker setup, channel packing, GLSL ES 3.00 unpacking, and probe grid sampling.

1. **Split static lightmaps**: Export static diffuse lighting as separate skylight and indirect bounce maps (or pack sky and bounce channels). That split lets designers tune or toggle bounce contribution cleanly at runtime without re-baking.
2. **Preserve directional response**: Store dominant incoming light slope (`dx, dy` or zenith elevation) inside the lightmap alpha channel. Normal-mapped brick, plaster, tile, and wood then respond with real surface relief instead of looking flat.
3. **Sample 6-direction ambient cubes**: Pack a coarse 3D grid of offline-baked `(+X, -X, +Y, -Y, +Z, -Z)` probes into a `Data3DTexture` or stacked atlas. Sample once per dynamic mesh using trilinear filtering and squared normal weights (`n * n`).
4. **Add baked contact AO**: Attach a silhouette-baked or radial contact AO card or second-UV AO mask beneath movable props. Objects sit firmly on floors with minimal fragment shader cost.

## Phase 2. Reflections and surface materials

Load [reference/materials-and-reflections.md](reference/materials-and-reflections.md) for octahedral mapping, box projection GLSL, Toksvig variance widening, clear-coat layering, and lattice tiling.

1. **Box-project octahedral probes**: Bake one octahedral environment probe per room or zone with a roughness MIP chain. Intersect reflection rays against the zone AABB for room-accurate parallax without binding cubemap arrays.
2. **Use planar mirrors selectively**: Reserve real-time mirrored-camera `WebGLRenderTarget` reflections (blurred by roughness) for flat water, polished floors, or glass on `balanced` and higher presets. Keep planar mirrors off on `low`.
3. **Widen roughness from normal variance**: Compute screen-space normal derivatives (`dFdx`, `dFdy`) and add high-frequency variance to `roughness^2`. This stops distant pixel sparkle and micro-facet shimmer before TAA runs.
4. **Layer clear coat and break repetition**: Combine physical clear-coat IOR layering with subtle edge wear on key trims. Add 3-tap triangular-lattice tiling via `textureGrad` so large floors avoid visible grid seams.

## Phase 3. Shadows, reduced passes, TAA, tone mapping, and quality presets

Load [reference/shadows-taa-and-quality.md](reference/shadows-taa-and-quality.md) for PCSS shader math, TAA reprojection, exposure math, and exact preset tables.

1. **Soften sun shadows efficiently**: Run a compact blocker search for penumbra width, then filter with a Poisson disk rotated by Interleaved Gradient Noise plus frame phase. Add an early-out when all blocker taps agree (`all-lit` or `all-shadowed`). Cache static sun shadow maps (`autoUpdate = false`) when the sun stays fixed.
2. **Downsample heavy volumetric and AO passes**: Render SSAO/GTAO and atmospheric or mist passes at `0.33x` to `0.66x` canvas resolution. Apply depth-aware bilateral upsampling before final lighting composition.
3. **Enforce pixel-capped quality presets**: Define explicit `low`, `balanced`, `high`, and `ultra` tiers with a hard pixel cap per tier (`dpr = min(devicePixelRatio, sqrt(pixelCap / (cssW * cssH)))`). Cap uploaded texture dimensions as well so Retina monitors never melt modest GPUs.
4. **Replace MSAA with TAA**: Jitter the projection matrix with an 8-sample Halton `(2, 3)` sequence and reproject history via previous frame matrices. Clamp history inside `3x3` YCoCg neighborhood bounds, reject depth mismatches, and accumulate extra crispness when the camera sits still.
5. **Apply highlight-weighted exposure and tone mapping**: Weight scene luminance so bright sky windows do not crush interior shadow detail, and finish with a custom filmic curve. Gate optional WebGPU `#edr` wide-gamut or HDR canvases behind clean WebGL2 SDR fallback detection.

## Phase 4. Browser resilience and `?qa` automation

Load [reference/resilience-and-qa.md](reference/resilience-and-qa.md) for context-loss recovery hooks, fallback error banners, and Playwright visual QA scripts.

1. **Handle WebGL context loss**: Listen for `webglcontextlost` and `webglcontextrestored`. Call `event.preventDefault()`, cancel active RAF loops, and snapshot camera pose, preset, and toggles. Rebuild targets on restore, or show a clear error card when initialization fails.
2. **Gate a `?qa` inspection API**: Attach a structured `window.__SCENE_QA__` controller when `location.search` includes `?qa`. Expose `setCamera`, `setPreset`, `toggleLayer`, `waitForConverged`, `getStats`, and `simulateContextLoss` via `WEBGL_lose_context`.
3. **Run real-browser checks before shipping**: Sweep `low`, `balanced`, `high`, and `ultra` presets across key viewpoints. Trigger simulated context loss, assert zero console or WebGL errors, and open screenshots by eye.

## Phase 5. Delivery format

Report every build or audit with three concise parts:

1. **Pipeline table**: Pass order, resolution scale (`1.0x`, `0.5x`, static bake), and which presets enable each pass.
2. **Preset matrix**: Active pixel cap, max texture dimension, shadow map size, planar mirror state, and TAA state for `low` through `ultra`.
3. **Verification summary**: Separate real-browser QA checks (`?qa` screenshots, frame times, context-loss recovery) from code-only checks or static builds.

# Soft Shadows, Reduced Passes, TAA, Exposure, and Quality Presets

Spend pixel-shader cycles strictly where human eyes resolve detail. Cap rendered pixel area explicitly and rely on temporal reconstruction instead of brute-force supersampling.

## 1. Soft sun shadows (PCSS + frame-rotated sampling)

Standard PCF renders uniform blur radii regardless of distance from the shadow caster. Percentage-Closer Soft Shadows (PCSS) give sharp ground contact shadows that soften smoothly further from occluders:

1. **Blocker search**: Sample an 8-tap Poisson disk rotated per pixel via **Interleaved Gradient Noise (IGN)** across the shadow cone. Count occluder depths closer than `receiverDepth - bias` and average them.
2. **Early-out**: Return `1.0` immediately when zero blocker taps hit geometry. Add an all-shadowed fast return (`0.0`) only when every search tap confirms deep solid occlusion well away from shadow penumbras so contact edges never leak light.
3. **Filtered penumbra**: Compute filter width `(receiverDepth - avgBlocker) / avgBlocker * lightWorldRadius`, then rotate a 12-to-16-tap Poisson disk by `IGN(gl_FragCoord.xy) + framePhase`. Let TAA smooth residual sample grain across 4 to 8 frames.
4. **Static sun cache**: Keep `renderer.shadowMap.autoUpdate = false` when sun angles never change dynamically. Render one crisp `2048` to `4096` shadow map at startup (plus `needsUpdate = true` only when large doors move) instead of re-rasterizing geometry every frame.

```glsl
float interleavedGradientNoise(vec2 xy, float frameIndex) {
  xy += 5.588238 * fract(frameIndex * 0.61803398875);
  return fract(52.9829189 * fract(dot(xy, vec2(0.06711056, 0.00583715))));
}
```

## 2. Reduced-resolution AO and atmospheric passes

Screen-space ambient occlusion (GTAO/SSAO) and volumetric god-ray or mist raymarches vary smoothly across pixels. Running them at native `2x` DPR burns `4x` to `9x` bandwidth with negligible visual improvement.

- **Resolution scale**: Render AO and atmospheric passes into a `0.33x` to `0.66x` offscreen `WebGLRenderTarget` (`low` `0.33x` or off, `balanced` `0.5x`, `high`/`ultra` `0.5x` to `0.66x`).
- **Bilateral upsample**: Combine the 4 nearest low-res samples weighted by `exp(-abs(sampleDepth - fullDepth) * edgeSharpness)`. Include a normal similarity weight when fog or dark halos threaten sharp foreground silhouettes.

## 3. Pixel-capped quality presets and idle throttling

Never pass `Math.min(window.devicePixelRatio, 2)` directly on large canvases. On a 5K monitor or high-DPI phone, full `2x` DPR overflows fragment budgets quickly. Solve effective DPR from an absolute **rendered pixel cap**:

```ts
export function computeCappedDpr(cssW: number, cssH: number, pixelCap: number): number {
  const area = Math.max(1, cssW * cssH);
  const maxDprForCap = Math.sqrt(pixelCap / area);
  return Math.max(0.5, Math.min(window.devicePixelRatio || 1, maxDprForCap, 2.0));
}
```

### Reference preset matrix

| Preset | Pixel cap | Max texture dim | Shadow map | AO & volumetrics | Planar mirrors | TAA |
|---|---|---|---|---|---|---|
| `low` | `900_000` | `1024` px | `1024` PCF / skip PCSS | Off or `0.33x` | Off (use oct probe) | Off (FXAA or native) |
| `balanced` | `1_600_000` | `2048` px | `2048` 12-tap PCSS | `0.50x` bilateral | Primary plane `0.5x` | On |
| `high` | `2_600_000` | `4096` px | `3072` 16-tap PCSS | `0.50x` to `0.66x` | Key planes `0.5x` | On |
| `ultra` | `4_200_000` | Uncapped (`<= maxTextureSize`) | `4096` cached/dynamic | `0.66x` | Key planes `0.5x` to `1.0x` | On + static accum |

### Touch defaults and cadence control

- **Touch detection**: Initialize `(matchMedia('(pointer: coarse)').matches || navigator.maxTouchPoints > 1)` to `low`. Cap uploaded textures at `1024` px and disable planar mirror render targets so mobile browsers stay thermally stable.
- **Paused and settled ~12 fps throttle**: Gate the `requestAnimationFrame` callback to `~83 ms` (~12 fps) when the viewer pauses or after TAA converges (`>= 16` static frames). Skip rendering altogether while `document.hidden` is true so hidden tabs burn zero GPU power.

## 4. Temporal Anti-Aliasing (TAA) over MSAA

Forward MSAA leaves specular highlight aliasing and post-effect shimmer untouched while consuming heavy VRAM bandwidth. Build a slim WebGL2 TAA resolve pass instead:

1. **8-sample Halton `(2, 3)` jitter**: Offset `projectionMatrix.elements[8]` and `[9]` by `(jitterX * 2 - 1) / renderW` and `(jitterY * 2 - 1) / renderH` per frame. Keep an unjittered copy for picking and screen-space overlays.
2. **Reprojection**: Compute velocity vectors from `prevViewProj` versus `currViewProj` (plus per-object previous model matrices for movers). Sample the previous resolved `RGBA16F` history texture cleanly with bilinear or Catmull-Rom taps.
3. **YCoCg neighborhood clamping**: Convert the current `3x3` pixel block to `YCoCg` luminance-chrominance space. Clip reprojected history inside the neighborhood color AABB or variance box so moving cameras leave minimal ghosting trails.
4. **Depth mismatch rejection**: Cut history blend weight sharply (`0.05..0.15` instead of `0.90`) whenever reprojected linear depth disagrees with current depth past `depthThreshold * linearDepth`.
5. **Static camera accumulation**: While camera and object matrices match the prior frame, keep cycling through all 8+ Halton samples (`alpha = 1 / min(accumCount, 32)`). Thin blinds, foliage, and PCSS noise then converge toward offline crispness without runtime cost.

## 5. Highlight-weighted exposure and HDR / WebGPU option

Naive average-luminance auto exposure blows out bright sun courtyards whenever dark interiors dominate the viewport.

- **Highlight-weighted luminance average**: Downsample `RGBA16F` scene color into a luminance MIP chain, down-weighting deep shadows (`luma < 0.03`) while bounding sun highlight weight. Interpolate `adaptedExposure` exponentially (`1 - exp(-dt * speed)`) so glare recovers smoothly across doorways.
- **Custom filmic curve**: Pass adapted HDR color through an AgX-style or custom rational shoulder/toe curve. Preserve warm highlight saturation instead of clipping sunbeams straight to flat white or neon yellow.
- **Optional HDR WebGPU canvas (`#edr`)**: When targeting Chromium or Safari with WebGPU EDR support under `#edr` or `?hdr`, configure `webgpu` with `toneMapping: { mode: 'extended' }` and `rgba16float` output. Fall back cleanly to WebGL2 SDR everywhere else.

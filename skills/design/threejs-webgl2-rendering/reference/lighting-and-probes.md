# Offline Lighting and Dynamic-Object Probes

Static geometry receives offline multi-bounce realism at near-zero runtime cost, while dynamic meshes query a compact 3D irradiance volume and contact AO.

## 1. Split skylight and indirect bounce lightmaps

Keep direct skylight and multi-bounce diffuse indirect illumination decoupled when exporting lightmaps from Blender Cycles or a custom baker.

| Strategy | Memory cost | Runtime control | Best use case |
|---|---|---|---|
| Two linear RGB+A atlases | 2x UV2 texture fetches | Full independent intensity, tint, and toggle for bounce | Interior scenes with strong sun-vs-shade contrast |
| Single atlas (Y/chroma split) | 1x RGBA fetch + 1 ratio scalar | Toggleable scalar bounce multiplier with fixed color hue | Tight VRAM budgets or mobile `low` preset |
| Baked irradiance + separate sun shadow | 1x diffuse lightmap | Live crisp sun penumbra over soft offline GI | Architectural demos with fixed bounce and real-time sun PCSS |

Normalize lightmap exports to linear `RGB16F` (EXR during bake) before quantizing into `RGBM` (`RGBA8`) or `ETC1S`/`UASTC` KTX2 textures with linear sampling. Keep seams padded by at least `8 px` dilation so bilinear filtering never pulls black gutters at lower MIPs.

## 2. Store directional light slope in alpha

Standard scalar lightmaps treat a wall as flat diffuse-uniform regardless of brick mortar, plaster grain, or wood relief. Encode dominant incoming light slope in the lightmap alpha channel so normal maps modulate baked lighting.

Practical single-channel slope packing for dominant sky-plus-bounce shading:

1. During the bake, trace the flux-weighted dominant tangent-space direction `L_dir` per texel.
2. With one scalar alpha channel `a` alongside irradiance `E`, store normalized tangent-plane elevation `a = clamp(0.5 + 0.5 * L_dir.z, 0.0, 1.0)` or half-Lambert directional ratio `H / E`.
3. At runtime, compute directional modulation from the surface normal map `N_ts` and lightmap alpha `a`:

```glsl
// Vertex / Fragment injection inside Three.js MeshStandardMaterial via onBeforeCompile
vec4 lmSample = texture2D(uLightmapBounce, vUv2);
float lmDir = lmSample.a * 2.0 - 1.0;

// Combine tangent normal tilt against baked dominant gradient direction
float tangentResponse = clamp(0.65 + 0.35 * normalTS.z * (1.0 + lmDir), 0.25, 1.35);
vec3 bakedIndirect = (uSkyIntensity * skyIrradiance + uBounceIntensity * lmSample.rgb) * tangentResponse;
```

When VRAM allows two directional channels in a compact secondary map, pack `(L_dir.x, L_dir.y)` and derive `L_dir.z = sqrt(max(1.0 - dot(xy, xy), 0.0))`. That gives full tangent-space `dot(N_ts, L_dir)` relief shading across every surface angle.

## 3. Sample a coarse 6-direction ambient-cube probe grid

Dynamic characters, carts, chairs, doors, and foliage cannot use static UV2 lightmaps cleanly. Evaluate a Valve-style 6-face ambient cube (`+X, -X, +Y, -Y, +Z, -Z`) interpolated across a coarse world-space 3D grid (`1.5 m` to `3.0 m` indoor spacing, sparser outdoors).

### Packing layout in WebGL2

WebGL2 supports `THREE.Data3DTexture` natively, eliminating manual slice interpolation overhead:

- Pack 6 directional faces into six `RGBA16F` or `RGBM` 3D textures, or stack 6 faces horizontally in one 2D grid atlas (`width = nx * 6`, `height = ny * nz`).
- Map world position to normalized `[0, 1]^3` grid coordinates and fetch once per vertex or fragment:

```glsl
uniform sampler3D uProbePosX;
uniform sampler3D uProbeNegX;
uniform sampler3D uProbePosY;
uniform sampler3D uProbeNegY;
uniform sampler3D uProbePosZ;
uniform sampler3D uProbeNegZ;
uniform vec3 uGridMin;
uniform vec3 uGridInvSize;

vec3 sampleAmbientCube(vec3 worldPos, vec3 worldNormal) {
  vec3 uvw = clamp((worldPos - uGridMin) * uGridInvSize, 0.0, 1.0);
  vec3 n2 = worldNormal * worldNormal;
  vec3 px = texture(uProbePosX, uvw).rgb;
  vec3 nx = texture(uProbeNegX, uvw).rgb;
  vec3 py = texture(uProbePosY, uvw).rgb;
  vec3 ny = texture(uProbeNegY, uvw).rgb;
  vec3 pz = texture(uProbePosZ, uvw).rgb;
  vec3 nz = texture(uProbeNegZ, uvw).rgb;

  vec3 cX = worldNormal.x >= 0.0 ? px : nx;
  vec3 cY = worldNormal.y >= 0.0 ? py : ny;
  vec3 cZ = worldNormal.z >= 0.0 ? pz : nz;
  return n2.x * cX + n2.y * cY + n2.z * cZ;
}
```

Make sure each axis branch reads only the chosen sign face when using separate samplers, or compute irradiance per vertex on small dynamic props. Evaluating per vertex on `low` and `balanced` saves 5+ fragment taps per pixel with negligible quality loss.

### Anti-pattern check for probes

- Do not generate dense `0.25 m` probe grids inside open exteriors or live CAD editors. Dense grids bloat asset downloads and cause staircase light leaks across thin walls. Keep spacing coarse (`>= 1.5 m`) and align cells with room walls or tag interior cells explicitly.

## 4. Add baked per-prop contact AO

Movable props look pasted on baked floors when shadow cascades lack fine texel resolution near floor contacts. Pair ambient-cube irradiance with one of two compact contact tricks:

1. **Baked skirt quad**: Attach a ground-hugging alpha-gradient card beneath chairs, wheels, planters, or crates tinted toward the surface shadow hue. Multiply gently instead of painting flat black so sunlit stone retains warm ambient bounce.
2. **Vertex AO / UV1 prop AO**: Bake tight self-occlusion (`0.3 m` ray distance) into vertex color red or a compact prop AO channel. Multiply that mask onto the ambient-cube indirect lighting before adding direct sun light.

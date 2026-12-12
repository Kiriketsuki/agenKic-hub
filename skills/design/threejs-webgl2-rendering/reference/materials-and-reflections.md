# Reflections and Surface Materials

Grounded reflections and alias-free micro-materials separate crisp real-time WebGL2 scenes from flat plastic renders.

## 1. Box-projected baked octahedral reflection probes

Standard infinite environment cubemaps slide along floors and walls inside rooms because reflection rays assume infinite radius. Fix this cheaply by baking one **2D octahedral probe** per room or zone with a roughness MIP chain. Intersect each reflection ray against that zone's axis-aligned bounding box (AABB) at runtime.

### Octahedral direction encode and decode (GLSL ES 3.00)

```glsl
vec2 octEncode(vec3 n) {
  n /= (abs(n.x) + abs(n.y) + abs(n.z));
  if (n.y < 0.0) {
    vec2 signNotZero = vec2(n.x >= 0.0 ? 1.0 : -1.0, n.z >= 0.0 ? 1.0 : -1.0);
    n.xz = (1.0 - abs(n.zx)) * signNotZero;
  }
  return n.xz * 0.5 + 0.5;
}
```

The fold above uses `n.y` (vertical up axis in Three.js) or `n.z` depending on baker convention. Check hemisphere orientation immediately after wiring the baker against an asymmetric landmark such as a bright window on `+X`.

### AABB parallax correction

```glsl
vec3 boxProjectDir(vec3 worldPos, vec3 reflDir, vec3 boxMin, vec3 boxMax, vec3 probePos) {
  vec3 invDir = 1.0 / (reflDir + vec3(1e-6));
  vec3 tMin = (boxMin - worldPos) * invDir;
  vec3 tMax = (boxMax - worldPos) * invDir;
  vec3 tFar = max(tMin, tMax);
  float dist = min(min(tFar.x, tFar.y), tFar.z);
  vec3 hitPos = worldPos + reflDir * max(dist, 0.0);
  return normalize(hitPos - probePos);
}
```

Map material `roughness` to the octahedral MIP level (`lod = roughness * maxMipLevel`) and read via `textureLod(uOctProbe, octEncode(correctedDir), lod)`. Blend between adjacent room probes using smooth doorway distance weights.

## 2. Optional planar mirrored reflections

Box-projected probes work well on curved or rough surfaces. Flat water planes, polished lobby stone, and large glass walls need real planar parallax to avoid reflection swimming.

- Render a mirrored virtual camera across the reflector plane `(point, normal)` into a half-resolution (`0.5x`) `WebGLRenderTarget`. Apply an oblique near-plane clip matrix so geometry behind the mirror drops cleanly during rasterization.
- Blur the planar render target with a small separable pass keyed to surface roughness. Semi-glossy tile (`roughness 0.15 to 0.35`) then stretches reflections naturally instead of acting like dry chrome.
- **Budget guard**: Enable planar mirrors only on `balanced`, `high`, and `ultra` presets, and skip off-screen planes via frustum plus camera facing dot tests. Fall back directly to box-projected octahedral probes on `low` and touch devices.

## 3. Normal-map variance to roughness widening (Specular AA)

High-frequency normal maps (brickwork, brushed aluminum, pool tiles, asphalt) swing rapidly within one distant pixel. Point sampling and standard MIP maps hide that variance and spawn sparkling fireflies that even TAA struggles to suppress.

Widen roughness directly from screen-space normal derivatives before evaluating the GGX NDF:

```glsl
float applyGeometricSpecularAA(vec3 worldNormal, float roughness) {
  vec3 dndu = dFdx(worldNormal);
  vec3 dndv = dFdy(worldNormal);
  float variance = dot(dndu, dndu) + dot(dndv, dndv);
  float kernelRoughness2 = min(2.0 * variance * 0.25, 0.18);
  float filteredR2 = clamp(roughness * roughness + kernelRoughness2, 0.0, 1.0);
  return sqrt(filteredR2);
}
```

Inject this via `onBeforeCompile` at `#include <roughnessmap_fragment>` (`roughnessFactor = applyGeometricSpecularAA(normal, roughnessFactor);`). When you control the baker, pair runtime derivative AA with offline **Toksvig MIP generation** that bakes normal-length attenuation into high roughness MIPs.

## 4. Clear-coat IOR layering and procedural surface craft

- **Clear-coat layering**: Configure physical `clearcoat`, `clearcoatRoughness`, and `ior` (`~1.5` for lacquer, ceramic glaze, wet stone, or glass) instead of cranking base specular reflectance upward. Keep clear-coat normals smooth over rough base diffuse textures.
- **Procedural wear and micro-bevels**: Darken tight crevices, brighten scuffed corners, and add chamfered edge highlights or split vertex bevels on architectural trims. Realistic specular rims on doorways and ledges immediately raise depth perception.

## 5. Triangular-lattice tiling without square grid repetition

Large stone decks, plaster walls, and water normal planes expose obvious square grid repeats beyond 3 to 4 tiles. Eliminate square periodicity using **3-tap triangular-lattice tiling** with explicit `textureGrad` derivatives to keep hardware anisotropic filtering intact:

```glsl
vec4 sampleTriLattice(sampler2D tex, vec2 uv) {
  const mat2 gridM = mat2(1.0, -0.57735027, 0.0, 1.15470054);
  vec2 skewed = uv * 3.464101615 * gridM;
  vec2 baseId = floor(skewed);
  vec2 f = fract(skewed);

  vec2 id0 = baseId;
  vec2 id1 = baseId + vec2(1.0, 1.0);
  vec2 id2 = baseId + (f.x > f.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0));

  vec3 b = f.x > f.y
    ? vec3(1.0 - f.x, f.y, f.x - f.y)
    : vec3(1.0 - f.y, f.x, f.y - f.x);

  vec2 ddx = dFdx(uv);
  vec2 ddy = dFdy(uv);

  vec2 off0 = fract(sin(vec2(dot(id0, vec2(127.1, 311.7)), dot(id0, vec2(269.5, 183.3)))) * 43758.5453);
  vec2 off1 = fract(sin(vec2(dot(id1, vec2(127.1, 311.7)), dot(id1, vec2(269.5, 183.3)))) * 43758.5453);
  vec2 off2 = fract(sin(vec2(dot(id2, vec2(127.1, 311.7)), dot(id2, vec2(269.5, 183.3)))) * 43758.5453);

  vec4 c0 = textureGrad(tex, uv + off0, ddx, ddy);
  vec4 c1 = textureGrad(tex, uv + off1, ddx, ddy);
  vec4 c2 = textureGrad(tex, uv + off2, ddx, ddy);

  vec3 w = b * b * b;
  w /= dot(w, vec3(1.0));
  return c0 * w.x + c1 * w.y + c2 * w.z;
}
```

Enable lattice tiling selectively on large continuous surfaces rather than every small prop. Pair with variance-preserving contrast blending only when sharp grout lines lose contrast inside blend zones.

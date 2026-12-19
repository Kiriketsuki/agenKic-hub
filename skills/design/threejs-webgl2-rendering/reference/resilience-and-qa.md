# Browser Resilience and `?qa` Visual Verification

Graphics fidelity matters little if a background tab loses its WebGL context cleanly or regressions slip past CI unnoticed.

## 1. WebGL context-loss recovery and clean error UI

Browsers reclaim GPU contexts during sleep, driver resets, OS GPU switching, or heavy VRAM spikes. Plan for recovery from day one:

1. **Snapshot state outside GPU objects**: Store camera position, quaternion, FOV, orbit target, active quality preset, layer flags, and UI selection in plain JavaScript state.
2. **Prevent fatal teardown**: Listen for `webglcontextlost` on `renderer.domElement`, call `event.preventDefault()`, cancel active RAF loops, and display an unobtrusive status banner (`"Restoring graphics context..."`).
3. **Rebuild and resume**: On `webglcontextrestored`, recreate render targets and probe textures, re-apply the saved snapshot, and resume rendering cleanly.
4. **Hard fallback banner**: Wrap renderer initialization and shader compilation in error handling so unsupported browsers display an accessible diagnostic card instead of a black canvas.

```ts
canvas.addEventListener('webglcontextlost', (event) => {
  event.preventDefault();
  cancelAnimationFrame(rafId);
  savedSnapshot = captureViewerState(camera, controls, activePreset, layerFlags);
  showOverlayNotice('Graphics context interrupted. Restoring scene...');
});

canvas.addEventListener('webglcontextrestored', async () => {
  await rebuildTargetsAndProbes(renderer, activePreset);
  applyViewerState(savedSnapshot, camera, controls, activePreset, layerFlags);
  hideOverlayNotice();
  startLoop();
});
```

## 2. Gated `?qa` runtime control and stats hook

Never leave debug camera globals open unconditionally in production, yet keep canvases inspectable for Playwright automation by gating a concise API behind `?qa`:

```ts
const params = new URLSearchParams(window.location.search);
if (params.has('qa')) {
  (window as unknown as Record<string, unknown>).__SCENE_QA__ = {
    setPreset: (tier: PresetName) => applyQualityPreset(tier),
    setCamera: (pos: [number, number, number], target: [number, number, number]) => {
      camera.position.set(...pos);
      controls.target.set(...target);
      controls.update();
      resetTaaAccumulation();
    },
    toggleLayer: (layer: string, visible: boolean) => setSceneLayer(layer, visible),
    waitForConverged: (minStaticFrames = 16) => waitFramesAfterIdle(minStaticFrames),
    getStats: () => ({
      preset: activePreset,
      dpr: renderer.getPixelRatio(),
      cssSize: [canvas.clientWidth, canvas.clientHeight],
      drawCalls: renderer.info.render.calls,
      triangles: renderer.info.render.triangles,
      textures: renderer.info.memory.textures,
      geometries: renderer.info.memory.geometries,
      frameMsAvg: perfRing.meanMs(),
      taaFrames: staticAccumCount,
    }),
    simulateContextLoss: () => {
      const ext = renderer.getContext().getExtension('WEBGL_lose_context');
      if (!ext) return false;
      ext.loseContext();
      setTimeout(() => ext.restoreContext(), 250);
      return true;
    },
  };
}
```

## 3. Automated Playwright visual QA workflow

Pair the `?qa` hook with a deterministic headless browser test before shipping rendering changes:

1. **Launch WebGL2 reliably**: Pass WebGL flags in headless CI (`--use-gl=angle`, `--use-angle=swiftshader` or local GPU driver) and await `?qa` initialization.
2. **Capture zero-error baseline**: Attach `page.on('console')` and `page.on('pageerror')` handlers and fail on any WebGL shader compile error or uncaught exception.
3. **Sweep presets and viewpoints**: Toggle `low`, `balanced`, and `high`, move through key hero poses via `setCamera`, await `waitForConverged()`, and assert `drawCalls` and `dpr` match preset caps.
4. **Exercise resilience**: Trigger `simulateContextLoss()`, confirm `getStats().taaFrames >= 1` resumes after restoration with intact camera state, and capture a post-restore screenshot.
5. **Inspect every PNG by eye**: Check distant normal-mapped surfaces for specular shimmer, prop bases for contact shadow grounding, reflections for room bounds, and HUD overlays for clipping.

## Source attribution

Architecture patterns and QA lessons in this skill synthesize practical techniques observed while inspecting `@Dimillian`'s **Afterlight** WebGL2 browser demo (`https://afterlight-piscine-des-ormes.openai.chatgpt.site/`).

# Xianlin campus · Filament experiment

An independent renderer for `njupt-twin/1`. The web client runs the official Filament 1.81.0 JavaScript/WASM runtime. The Windows executable uses native Filament C++ and Vulkan. Both read only `manifest.json` and `twin.pack`: the eager section first, then the visible 128 m sections. The client requires a genuine HTTP 206 for each individual web range; it never falls back to downloading the whole pack. A chunk replaces its buildings’ coarse batches only after its geometry is ready. No observation image is included.

## Run

From this folder, with the campus compiler’s output in `../../build/twin`:

```sh
python tools/stage.py
python tools/serve.py --data ../../build/twin --port 8862
```

Open `http://127.0.0.1:8862/`. Drag to orbit/tilt, right-drag or Shift-drag to pan, scroll to zoom, and click a building to identify it. On touch screens use a two-finger drag/pinch. Time is an ISO instant with a required UTC offset; the default is Beijing at 10:00 on June 21, 2026. Pass `rooms=2,5,9` for the lit room indices; only room-emissive material at night responds. Use encoded offsets, e.g. `?time=2026-06-21T21:00:00%2B08:00&rooms=2,5,9`. The room list is the caller’s input, not a randomly simulated occupancy model. The optional `camera` query resolves a camera JSON file on the same server.

For a clean Windows SDK build (MSVC 2022, x64), run `tools/stage.py` with Python 3.12+. Use the SDK and header locations it prints. Passing `--sdk PATH` reuses an existing SDK; the official Windows SDK download is large.

```powershell
cmake -S . -B out/build -G 'Visual Studio 17 2022' -A x64 "-DFILAMENT_ROOT=$sdk" "-DSUPPORT_HEADERS=$headers"
cmake --build out/build --config Release
$exe='out/build/Release/campus-filament.exe'
& $exe view --data ../../build/twin --material out/vendor/surface-native.filamat
& $exe render --data ../../build/twin --camera camera.json --time '2026-06-21T10:00:00+08:00' --material out/vendor/surface-native.filamat --out campus.png
& $exe benchmark --data ../../build/twin --material out/vendor/surface-native.filamat --out native.json
```

The portable Windows zip contains the executable, native shader, measurement DLL and a compiled campus fixture under `data/`; from the unzipped folder use `.\campus-filament.exe view --data data --material surface-native.filamat`. Native camera JSON uses `position`, `quaternion` (xyzw, camera-to-world, −Z forward and +Y up), `fov_v_deg`, `width` and `height`. An optional `--rooms lights.json` takes an integer array. Native readback emits the exact requested PNG dimensions. Two independent calibrated observation poses were exercised at 1920×1080; only derived output imagery was rendered.

The optional native draw-count layer needs the headers from Khronos Vulkan-Headers v1.4.321. Configure `-DVULKAN_HEADERS=C:/path/to/Vulkan-Headers-1.4.321/include` and rebuild. Before running the native benchmark, set `VK_LAYER_PATH` to the directory containing the DLL and JSON, and `VK_INSTANCE_LAYERS=VK_LAYER_CAMPUS_draw_count` **in the benchmark process environment only**. No system registration. Without instrumentation `mean_draw_calls` is null, never substituted with scene object counts.

## Matched four-view comparison

The current acceptance fixture is the full campus scene at `twin@0e60ee0`: 20 detail chunks, eight detailed buildings, 808 trees, 629 room IDs and a lowered lake. The 2,802,268-byte pack has SHA-256 `e3043752e84d050ec9eae2233b3d9a5717e0eb9cbd3cd3d74d60f840ddd96595`. It is byte-identical to the peer renderer's round-two fixture. The experiment freezes the input; later authoring changes require a fresh paired capture.

`benchmarks/round2/gate.json` and `teaching.json` are the unmodified reference cameras from the other renderer. The local time is September 21, 2026 in Nanjing, not an arbitrary summer midday. The last three images share the exact same transform and vertical field of view. The night window switch selects the first 314 **room identifiers** by SHA-256 order; the 309 enabled glass instances in this view have those IDs. It is a controlled input, not an occupancy prediction.

| Image | Beijing time | Active triangles | Tree crowns loaded | Luma p10 / p50 / p90¹ |
|---|---:|---:|---:|---|
| A · south plaza and round hall | 12:00 | 660,759 | 777 | 58 / 126 / 180 |
| B · teaching blocks | 12:00 | 625,187 | 589 | 49 / 124 / 183 |
| C · same teaching camera | 17:30 | 625,187 | 589 | 44 / 107 / 139 |
| D · same teaching camera | 20:00 | 625,187 | 589 | 12 / 30 / 51 |

¹ Luma on 8-bit sRGB pixels, `(54R+183G+19B)>>8`. No shot contained a pixel with all three RGB channels at or above 250. A and B's submitted triangles match the reference exactly. Color grading intentionally remains the responsibility of each renderer; these are not copies of the reference PNGs.

To reproduce all four 1920×1080 images, controls and a pixel-level report:

```sh
python benchmarks/round2/capture.py --render PATH/TO/campus-filament.exe --data PATH/TO/twin --material out/vendor/surface-native.filamat --out out/captures --control --ablations
python benchmarks/round2/verify.py --capture out/captures --reference PATH/TO/reference-captures --data PATH/TO/twin --out out/captures/metrics.json
```

The camera matrices, model hash, selected window IDs, dimensions and clocks are matched. Absolute metric thresholds are not a measure of closeness to a photograph. The camera receipt identifies the visible subset and counts per shot, so a bright coarse mass cannot pass as a detailed facade. No source footage or observation photos are distributed.

### Geometry and light

* **Detail activation:** geometry is inserted before coarse IDs are retired. The section's actual detailed IDs must agree with the manifest; each replaced building is retired once. Missing normals are repaired before tangent construction: incident area-weighted normal, then an outward mesh-local direction for an entirely collapsed neighborhood. In this fixture 46 quantized crown-tip normals in six foliage meshes touch only degenerate triangles. This previously aborted entire tree-bearing sections; valid source normals are not changed. All eight detailed IDs retire 16 coarse batches; the remaining 109 coarse-only buildings stay visible.
* **Lighting:** sun direction in local east/north/up coordinates drives direct illuminance, colour, exposure and a procedural angular sky. Altitude-dependent linear RGB sky and haze are shared between the cubemap, lighting and glass/water response. Four 2048-pixel shadow cascades cover 820 metres. Baked vertex AO modulates indirect light; Filament SSAO models additional contact occlusion. ACES and FXAA operate after HDR lighting.
* **Materials:** the chapter's 12 material patterns share a procedural shader. Glass reflects the sky using its view angle; water combines three animated, phase-warped wave bands, Fresnel and a solar glint. Only selected room-emissive glass lights at night; bloom spreads its highlights. A matched all-dark control isolates that circuit.
* **Effect switches tested on the Windows GPU:** maximum RGB-channel change **>32/255** occurred in 130,428 pixels for the B shadow switch, 6,942 for SSAO, 3,146 for a water phase shift in A, 9,682 for the half-on versus off night state and 213 for bloom alone. See `benchmarks/round2/windows-captures.json` for the full hashes and outputs.

### Runtime costs

| Windows native Vulkan, RTX 5060 Laptop | Result |
|---|---:|
| Fixed 960×540 orbit, wall-clock duration | 30.001 s |
| Frames completed (GPU fence before next frame) | 13,237 |
| Eager first frame | 263.91 ms |
| Mean / P95 completed frame | 2.266 / 2.657 ms |
| Vulkan draw commands / frame, including cascades and post-processing | 1,185.39 |
| Pack bytes at first frame / full orbit | 1,220,700 / 2,802,268 |

This is an unpaced native offscreen render on the real Windows GPU, not a display refresh rate or an Android score. The orbit starts at (−40, −705, 113), looks at (−40, −545, 8), radius 160 m, vertical field of view 50°, June 21 at 10:00 Beijing. Draws are intercepted with the private Vulkan layer, not estimated from scene object counts. Manifest bytes (24,518) are separate from pack bytes.

The production web files, including the official engine and the web shader, total **4,897,060 bytes raw / 1,950,516 bytes gzip**, excluding campus data. Each resource is compressed separately, at level 9. `python tools/size.py` recomputes the distribution payload; `python tools/lines.py` counts physical first-party renderer lines (including comments/blank lines), with the test/build tools separate. This revision contains **1,132 hand-written renderer lines** (including 440 Android runtime lines) and **535 separate tooling/test lines**. Source files, metrics and exclusions are enumerated under `benchmarks/round2/`.

### Browser checks

The real WebGL2 runtime was exercised at noon and at night with the teaching camera. Each run made 16 independent single-range requests, all HTTP 206, replaced eight detail IDs / 16 coarse batches, loaded 589 tree crowns, reported no runtime error, and picked `仙林/教4` on the foreground facade. The number of emitting glass instances changed from 0 to 309. This check used desktop Chromium with SwiftShader; it is functional coverage, not a Windows or mobile Web performance benchmark. The older, smaller scene's results in `results/` are retained as historical evidence only.

```sh
node tests/pack.test.mjs PATH/TO/twin
python tests/browser-round2.py --chrome PATH/TO/chromium --url http://127.0.0.1:8862 --data PATH/TO/twin --out out/web-round2
```

### Android native

The round-two Android client uses the official Filament Android JNI runtime on a native Surface rather than embedding a browser. Android-specific installation/build details and the separate on-device or emulator evidence live in `android/`. The historical first-round WebView package is not evidence for the native route.

The signed APK is 9,474,929 bytes (SHA-256 `11c6212f3cd87e1b2ebb2e8bb14839c09c36582e59a8c30d67b9b0665bc51577`). On the API-36 x86_64 emulator, native Vulkan/SwiftShader rendered the teaching courtyards, roof equipment and trees. The rendered-area check returned 2,432/2,432 non-black samples across 44 colour levels. The real ARM64 handset was not used; the ARM64 native library and APK signature were verified. An initial emulator GLES run showed a black surface and is not counted as a successful rendering backend.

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

## What is measured

The shared 30-second orbit looks at (−40, −545, 8), radius 160 m, eye 105 m above target, 50° vertical field of view, 960×540. The test pack SHA-256 is `37479bd6703849fad535cb28fddca26e1ab6b77ec17e530fba4b9d6b9aefb8b2`. Do not compare these results to another scene or claim phone performance from desktop numbers.

| Backend | First frame | Eager payload | Mean / P95 frame | Draw API calls / frame |
|---|---:|---:|---:|---:|
| Windows, RTX 5060 Laptop, native Vulkan | 283.4 ms | 892,660 B | 0.687 / 0.776 ms | 249.19 |
| Windows, RTX 5060 Laptop, Chrome 158 / ANGLE D3D11 | 1,462.6 ms | 892,660 B | 4.177 / 4.300 ms | 250.19 |
| Cloud, Chrome 158 / software SwiftShader | 597.3 ms | 892,660 B | 274.1 / 333.3 ms | 249.08 |

Desktop native numbers measure a synchronous offscreen, unpaced harness, **not display refresh rate**. Browser records intervals between actual Filament frame submissions; skipped animation callbacks do not earn frames. Web counters wrap WebGL2 draw calls, not app batch counts. `first_frame_download_bytes` sums encoded resource bodies observed by the browser before its first displayed-frame callback, including the web engine; the Windows loopback server served uncompressed assets (5,801,918 B). It excludes HTTP headers. Eager-only bytes are reported separately. `?bench=1&width=960&height=540` populates `window.twin.benchmark`; `tools/win-bench.ps1` uses an isolated Chrome profile, checks GPU identity and writes JSON + PNG. The JSON in `results/` is measured output, not estimates.

The complete static web distribution, including JS, WASM and material but excluding campus data, is **1,947,943 B gzip** (per-file compression; see `results/web-size.json`). `python tools/size.py` recomputes it after any change. The native and web shader packages both use the same material source. Geometry is expanded and batched per building/coarse flag/material/lighting state: 82,289 triangles across the eager+detail fixture. This costs more vertex memory than hardware instancing; batched buildings remain individually pickable.

## Rendering

The material handles plain, tile, brick, stone, paving, asphalt, grass, glass, metal, water, foliage and bark. Grout is filtered in screen space, water animates its tangent-space normals, room glass changes emission only when requested. The shader uses packed UVs in metres, baked vertex AO and Filament PBR. Fixed-site astronomical sun direction, three shadow cascades, irradiance lighting, a uniform day/night sky, SSAO, ACES tone mapping, bloom and FXAA are enabled in both front ends. These are prototype choices: sky is not a weather simulation, and rough unmapped buildings remain coarse. There is no photo texture, synthetic room data, or claim of whole-campus geometric fidelity.

## Android

`tools/android.ps1 -Data <build/twin>` produces a locally test-signed **offline Android WebView APK**, not a JNI/Vulkan port. It embeds the same official Filament WASM, shader, renderer and compiled pack. Its HTTPS asset interceptor implements bounded range reads without Internet permission. Building requires JDK (`javac`, `jar`, `keytool`), Android platform 36 and build tools 36.0.0. The packaged archive was checked, v2/v3 signatures verified, and the embedded pack and viewer compared to the build inputs. **Not installed or benchmarked on a physical phone.** On a spare test handset, launch the optional benchmark with the Activity’s boolean extra `benchmark=true`; it writes `benchmark.json` in the application’s own files after the 30-second orbit.

## Tests

```sh
node tests/pack.test.mjs ../../build/twin
python tests/browser.py --chrome /path/to/chromium --url 'http://127.0.0.1:8862/?width=960&height=540'
```

The first test checks packed mesh indices, finite vertices, sun, quaternion sign and frustum behavior against the real pack. The browser test verified that choosing the teaching block returns `仙林/教3`, then dragged/zoomed and checked that the image changed. Android package tests are independent of runtime acceptance.

Source size (renderer, physical lines including comments/blank lines, excluding external SDKs and binaries): 619.

Source size (support, physical lines including comments/blank lines, excluding external SDKs and binaries): 209.

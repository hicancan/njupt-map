# Campus renderer · wgpu

A standalone Rust client for `njupt-twin/1`. Point it at a directory containing a compiled **manifest.json** and **twin.pack**. Camera and time are the only external view inputs; room lights are an optional set of manifest room indices. No map source, photographic observations, textures, or network service is required for native rendering.

## Run

From this directory, with Rust/Cargo installed:

```sh
cargo test --locked
cargo run --locked --release --bin render -- --data ../../build/twin --view
cargo run --locked --release --bin render -- --data ../../build/twin --camera benchmarks/camera.json --time 2026-06-21T10:00:00+08:00 --out day.png
cargo run --locked --release --bin render -- --data ../../build/twin --camera benchmarks/camera.json --time 2026-06-21T21:00:00+08:00 --lights '[319,334,369]' --out night.png
cargo run --locked --release --bin render -- --data ../../build/twin --bench
```

`--view`: drag to orbit, right-drag to pan, wheel to zoom, click a building to show its public ID in the title. Headless output uses the same pipeline as the window. Windows can select `WGPU_BACKEND=vulkan` or `dx12`. Camera coordinates are local meters east/north/up, quaternion **xyzw camera-to-world, -Z forward, +Y up**, FOV vertical in degrees. ISO times with offsets describe instants; unqualified times mean Beijing.

### Browser distribution

Use Rust with wasm32 support, wasm-bindgen-cli 0.2.130 and Binaryen wasm-opt (measured with version 125):

```sh
rustup target add wasm32-unknown-unknown
cargo install --locked wasm-bindgen-cli --version 0.2.130
python build-web.py                                  # default: dual, emitted to web/
python build-web.py --variant webgpu-only --out results/webgpu-only
node serve.mjs ../../build/twin 8317 127.0.0.1 results/webgpu-only
```

The optional last server argument chooses a distribution. Omit it to serve the default dual build. Use `?bench=1` for a 30-second browser orbit and `?backend=webgpu` or `?backend=gl` to force a backend. Tap to select; two fingers pan/pinch. This server verifies a one-range HTTP 206 for chunks; HTTP 200 or a mismatched range fails rather than falling back to the whole pack.

| Web build | WASM gzip | Static renderer gzip | With eager pack prefix only | With eager and manifest |
|---|---:|---:|---:|---:|
| Round-two reference | 1,111,233 B | 1,130,768 B | 1,523,099 B | 1,526,890 B |
| Round-three default dual | 715,163 B | 734,781 B | 1,127,112 B | 1,130,903 B |
| Round-three WebGPU-only | **159,103 B** | **172,875 B** | 565,206 B | 568,997 B |

The 350 KB target applies to **WASM**, so the WebGPU-only build clears it. The table sums separately gzipped static files, the 392,331-byte compressed eager section and the 3,791-byte compressed manifest of the pinned e304 package. It is a transfer budget, not the actual HTTP 206 traffic of the included test server, which currently serves ranges uncompressed. The rest of the map is streamed later.

Both builds use size optimization, fat LTO, one codegen unit and abort-on-panic. Binaryen strips nonessential sections and measures an `-Oz` candidate. For dual, `-Oz` reduces raw WASM but raises gzip from 715,163 to 738,016 bytes, so the smaller on-wire candidate wins. WebGPU-only selects `-Oz`; its wasm32 Cargo tree contains no Naga, wgpu-core, wgpu-hal or glow. Dual needs the WGSL-to-WebGL toolchain and still exceeds the target.

Dual tries WebGPU first and uses a fresh canvas for WebGL 2 on adapter/context initialization failure. The small build only contains the browser WebGPU path; it will not silently switch renderers. Use HTTPS or loopback, and check the actual device rather than browser names alone: secure context, `navigator.gpu`, a non-null adapter and a working device/driver are separate gates. [Chrome's overview](https://developer.chrome.com/docs/web-platform/webgpu/overview) distinguishes platforms and devices; [Safari 26 adds WebGPU](https://webkit.org/blog/17333/webkit-features-in-safari-26-0/); [Firefox's platform notes](https://developer.mozilla.org/en-US/docs/Mozilla/Firefox/Experimental_features#webgpu_api) distinguish Windows, Apple Silicon and other platforms. These are compatibility pointers, not claims that this app was exercised on every browser. We retain the dual default. A small WebGPU first load with a separately fetched fallback is a future deployment option, not a change in these builds.

### Native offline Android APK

The current Android target links this crate as `libcampus_render.so` and presents on an Android NativeActivity Vulkan surface. It uses the same NJTS decoder, range culling, geometry, room lights and WGSL as the native desktop renderer. It has no DEX, HTML, JavaScript, WASM, browser engine or Internet permission. See [android/README.md](android/README.md) for the build and independent emulator check. The previous WebView package remains only a historical measurement.

## Rendering and cost

The loader validates mesh ranges/indices, handles shared palette references and per-instance quantized transforms, and retires only the matching coarse building after successfully accepting detail. Current prototype bakes loaded world-space vertices into one indexed batch. This gives **4 draws/frame** independent of visible building count (two shadow cascades, opaque geometry, full-screen resolve); rebuilding a batch on every loaded tile or lighting change is a CPU/memory tradeoff. For many detailed blocks, use separate persistent tile/instance buffers and measure memory before expanding campus coverage.

The fragment shader implements GGX/Schlick microfacet lighting, 12 physical-scale procedural material patterns, roughness/metallicity, and baked vertex AO. Sun direction uses Nanjing latitude and longitude and the actual date/time. Two camera-following shadow projections cover a near and far radius; the opaque pass writes compressed radiance plus octahedral normal/log-depth. The full-screen resolve adds depth-neighborhood ambient occlusion, analytic sky, aerial haze, bloom and contrast-based edge smoothing, then applies a filmic curve. Water varies with elapsed time. Room windows emit after dusk only when their room is in the supplied set. The mark-up/pixel art of real buildings still comes from compiler output; shading cannot reconstruct an unmodeled building.

## Round two: lighting and window reflections

Shadows use two 2048², texel-stabilized, overlapping PCF cascades. The full-screen pass uses both the authored vertex AO and nearby depth/normal samples. A common single-scattering approximation supplies sunlight, sky reflections, the horizon and distance haze; an analytic neutral ground plane fills missing outer basemap geometry without inventing mountains. Glass and water use Fresnel and bounded screen-space ray marching with reflected sky as fallback. Small and large water waves break up reflections. A solar-elevation exposure and a fitted ACES display transform preserve wall and roof tone in the midday scenes. Off-screen objects do not appear in screen-space reflections, and the water remains stylized.

To reproduce the four native 1920×1080 views (two at noon, 17:30 and 20:00 Beijing), run:

```sh
python benchmarks/round2/capture.py --render target/release/render --data ../../build/twin --out results/round2
```

The two cameras are scene compositions informed by BV1934y1g7zT at 282 s (southern approach, gate slab and round hall) and BV1bN41177FV at 189 s (teaching courtyards); they are not solved poses. B/C/D share the same serialized camera. At night the script lights 314 of 629 manifest room IDs, chosen deterministically by their hashed names. No observation images are distributed.

The expanded scene is byte-identical at `twin@2cc537f` and `twin@0e60ee0` (SHA-256 and all sample receipts in [benchmarks/round2/windows.json](benchmarks/round2/windows.json)). On RTX 5060 Laptop Vulkan the two cameras draw 660,759 and 625,187 triangles respectively. Midday, no pixel has all channels at or above 250/255, and the teaching shot's tenth and ninetieth luma percentiles are 51 and 179. An all-dark control changes 21,648 pixels against the 20:00 capture, with the same camera, light direction and pack. The two daytime, dusk and night frames were visually checked side by side. Distant structures still use the authored coarse representation.

On the same Windows machine, Chrome produced 30-second orbit runs on WebGPU and WebGL 2 without errors. At 960×540, mean frame intervals were 4.32 and 4.44 ms respectively, first eager frame 256 and 679 ms. Both used four draws, requested the eager range plus 20 detail chunks and correctly picked 教3. These are offscreen/native and headless-browser measurements, not promises about phone/interactive frame rates.

## Matched native orbit

See [benchmarks/round2/matched-native-windows.json](benchmarks/round2/matched-native-windows.json) for the round-two renderer on the same scene, orbit, solar instant and completion clock as the Filament 960×540 benchmark. The eager clock stops at the first completed GPU frame; the 30-second clock begins after loading initial visible detail. The benchmark allows no GPU frame pipelining. Run with `--bench --width 960 --height 540` for parity and `--bench --width 1920 --height 1080` for the separate full-HD result.

| RTX 5060 Laptop Vulkan, native offscreen | Eager frame | Mean completed interval | P95 | Frames |
|---|---:|---:|---:|---:|
| 960×540 | 385.346 ms | 1.119 ms | 1.219 ms | 26,810 |
| 1920×1080 | 223.836 ms | 2.061 ms | 2.341 ms | 14,559 |

Both runs used 4 render-pass draws per frame and read 1,220,700 pack bytes for the eager frame and 2,802,268 in total (manifest 24,518 bytes separately). The first-frame numbers are single observations, sensitive to driver/pipeline cache and process startup. `python tools/footprint.py` counts first-party physical lines using the same split as Filament and gzips each actual web resource separately at level 9.

The current browser distribution totals **4,640,880 B raw / 1,130,768 B gzip**, with the scene excluded. First-party physical source: **2,293 runtime lines** (1,833 desktop/shared/Web; 460 Android host) and **487 tooling/test lines**. Full per-file accounting in [benchmarks/round2/footprint.json](benchmarks/round2/footprint.json). Adding the Android target did not change the Web WASM or JavaScript bytes. The verified dual-ABI native APK is **15,671,997 B**, including the scene; its 640×480 emulator test is functional coverage, not phone performance.

### Round-three startup experiment: not adopted

Windows RTX Vulkan, the same 960×540 orbit and pack. Each pair executes the original first-frame probe, a new 22.1 process with a never-used app cache and a 30-second orbit, another 22.1 process loading that cache and running the same orbit, then a serial 22.1 first-frame probe. The candidate's three miss trials all completed below 250 ms, but their median is slower than the same-session original median. The native path stays on verified 0.20 without the experimental split or cache.

| First complete eager GPU frame | Samples (ms, run order) | Median | Min – Max |
|---|---:|---:|---:|
| Original 0.20, same session | 343.021 / 194.735 / 201.645 | 201.645 | 194.735 – 343.021 |
| 22.1, empty app cache | 212.674 / 239.040 / 217.807 | 217.807 | 212.674 – 239.040 |
| 22.1, validated cache reload | 213.008 / 206.586 / 204.254 | 206.586 | 204.254 – 213.008 |
| 22.1, empty cache, serial diagnostic | 211.982 / 213.673 / 230.912 | 213.673 | 211.982 – 230.912 |

Each reload consumed the previous trial's 96,378-byte Vulkan cache. Median pipeline setup went from 19.26 to 10.77 ms; Vulkan instance initialization still took around 147–149 ms and device creation 45–46 ms. Cache lookup and compilation count before the GPU-completed frame; cache persistence is afterward. These fresh processes miss the explicit application cache, without resetting OS or NVIDIA driver caches. The four matched 1080p images have the same PNG hashes and every pixel is identical. See [round-three evidence](benchmarks/round3/evidence.json) for phase breakdown and Web/Android receipts.

## First-round reference measurements

One fixed 960×540 orbit, 50° vertical FOV, aimed at (-40,-545,8), eye offset (160 sin θ,-160 cos θ,105), θ covering 2π in 30 s. Time 2026-06-21 10:00 Beijing. Scene pack SHA-256 `37479bd6703849fad535cb28fddca26e1ab6b77ec17e530fba4b9d6b9aefb8b2`: 20,167-byte manifest, 892,660-byte eager, 181,144-byte detail block, **82,190 rendered triangles** with detail. This is the compressed 教3 test scene, not a claim for the final campus.

See [benchmarks/windows.json](benchmarks/windows.json) for exact samples. Browser values measure RAF intervals of a dedicated headless Chrome window and initial eager presentation from JS entry; local Vulkan values measure blocking offscreen frame completion since native entry, not desktop presentation FPS. First-frame resource body bytes in the JSON include JS/WASM and are distinct from scene bytes; the test served uncompressed files on loopback rather than emulating CDN latency.

| Windows test | First frame | Mean frame | P95 frame | Scene bytes before first frame / total |
|---|---:|---:|---:|---:|
| Native Vulkan, RTX 5060 Laptop | 207.47 ms | 0.3001 ms | 0.3527 ms | 912,827 / 1,093,971 read locally |
| Chrome WebGPU | 229.60 ms | 4.204 ms | 4.30 ms | 912,827 / 1,093,971 fetched |
| Chrome WebGL 2, ANGLE D3D11 / RTX 5060 Laptop | 388.10 ms | 4.169 ms | 4.30 ms | 912,827 / 1,093,971 fetched |

Both Chrome runs returned building ID **仙林/教3** and displayed the campus in screenshots. Both recorded exactly two pack ranges: bytes 0–892659 and 892660–1073803. WebGPU did not disclose an adapter model. On Linux, the headless CLI rendered day and night using Vulkan SwiftShader. Switching all 58 room IDs present in the test chunk on at night changed 13,327 of 518,400 pixels (maximum channel difference 230). Room-selected tests verify the neighbor remains unlit. Four Rust regression tests cover validated detail replacement, palette reuse, exact ray hits, per-room lighting and UTC+8 solar timing.

The minimal website (`index.html`, `app.js`, generated wasm and JS) is **1,127,679 bytes** summed after gzip level 9 per file; scene excluded. Source line counts (`splitlines`, including blank lines and comments, excluding generated files and locks): 1,589 Rust/WGSL/browser; 61 Android host/manifest; 168 test, build and server. The historical WebView debug APK was **2,220,840 bytes**. That measurement does not describe the current NativeActivity package. D3D12 is a supported native backend but was not benchmarked. Campus-wide recognition accuracy, matched-photo IoU, and comparison to the existing online map are separate evaluations.

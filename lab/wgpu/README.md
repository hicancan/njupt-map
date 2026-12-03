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

### Browser and phone browser

```sh
rustup target add wasm32-unknown-unknown
cargo install --locked wasm-bindgen-cli --version 0.2.130
python build-web.py
node serve.mjs ../../build/twin 8317
```

Open `http://127.0.0.1:8317/`. Use `?bench=1` for the paired 30-second route, `?backend=gl` to force WebGL 2, `?backend=webgpu` to force WebGPU, `?time=2026-06-21T21:00:00%2B08:00&lights=[319,334]` to view lights. Tap to select; two fingers pan/pinch. The benchmark writes JSON to the disclosure panel and `window.campusMetrics`. To serve a real device use HTTPS, or loopback via a user-approved USB reverse. Do not enable unsafe browser flags for production.

WebGPU is tried first. If its adapter or context creation fails, a fresh canvas tries WebGL 2; both backends share scene, materials and camera code. The build script adapts the retired WebGPU component-limit key at the wasm import boundary for present-day browsers. No browser globals are changed. The static host streams a **single byte range** per fetch: manifest → eager → one request per first visible chunk. A server returning 200 or a mismatched Content-Range fails without accepting the full pack. Wheel/pinch navigation considers chunks not yet seen; ID picking tests bounding boxes then actual triangles.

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

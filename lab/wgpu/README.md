# Xianlin campus renderer

This standalone Rust client reads only a compiled `njupt-twin/2` manifest and pack. It uses the same scene decoder, material shaders, cascaded shadows, sky, water, room lighting and picking on the web and on native devices.

## Run

From the repository root, produce the scene with `uv run python -m src.twin --out build/twin`. Then:

```sh
cd lab/wgpu
cargo test --locked
node --test tests/loader.mjs tests/preview.mjs tests/runtime.mjs
node tests/http-pack.mjs ../../build/twin
cargo run --locked --release --bin render -- --data ../../build/twin --view
cargo run --locked --release --bin render -- --data ../../build/twin --camera benchmarks/camera.json --time 2026-06-21T10:00:00+08:00 --out day.png
cargo run --locked --release --bin render -- --data ../../build/twin --bench
```

Drag to orbit, right-drag or shift-drag to pan, scroll to zoom and click to pick a building. Cameras are east/north/up in meters, with a camera-to-world xyzw quaternion, camera −Z forward and +Y up. Unqualified ISO times use Beijing time. Pass an array of manifest room indices with `--lights`.

## Web

For the typed attach API and integration example, see [Browser renderer API](PREVIEW.md).

Install the wasm32-unknown-unknown Rust target, wasm-bindgen-cli 0.2.130, Binaryen wasm-opt and Node 22+ (for the browser tests).

```sh
python build-web.py --out results/site --report results/distribution.json
node serve.mjs ../../build/twin 8317 127.0.0.1 results/site
```

Open `http://127.0.0.1:8317/` or serve the built site over HTTPS next to the data. The default site contains two independently downloadable packages. When WebGPU is available, only the small WebGPU-only package is imported. Without the API it goes straight to the dual package and WebGL 2. If the small package cannot initialize a working renderer, the page creates a fresh canvas and imports the dual package on demand. Both paths reuse the same manifest and eager bytes. An explicit `?backend=gl` or `?backend=webgpu` is a diagnostic override. Single-variant lab distributions are still available with `--variant dual` or `--variant webgpu-only`.

Each pack span is a mandatory raw deflate stream. Its `offset` and `length` address wire bytes; `raw_length` validates the resulting NJTS section. The browser uses its built-in `DecompressionStream("deflate-raw")`, with no additional decoder or alternative file. Native desktop and Android use the same bounded Rust decoder. The first display uses only eager local meshes. The palette is fetched once after that presentation, just before the first eligible chunk. Its mesh indices are 0 through P−1; local references in *each* other section are offset by P. Bad references, incorrectly flagged meshes and failed or combined byte ranges do not retire coarse geometry. The legacy benchmark requires an exact single-range HTTP 206 response. The browser API also handles a bounded single full-file response as described in its integration guide.

All manifest chunks receive a fixed rank by squared horizontal distance from their center to the default camera eye (−40, −705, 113 m), with manifest index breaking ties. The client's frustum filters this order: it fetches the nearest eligible unrequested chunk, then checks the current camera again. Ranking the entire campus does not imply fetching every chunk on one orbit. Validated detail replaces only its own coarse buildings. Persistent per-chunk GPU buffers avoid rebuilding the entire loaded campus; the opaque pass and each shadow cascade cull batches against their actual mesh bounds.

## Measure

```sh
node tests/browser-smoke.mjs /path/to/chrome ../../build/twin results/site results/browser
```

The harness opens only temporary, isolated Chrome profiles. It runs the default 30-second 960×540 orbit, a fixed-camera eager/detail visual comparison, a missing-API check and an adapter-refusal check. It records real WASM requests, 206 ranges and body sizes. The visual probe holds camera and water time constant, hides the interface and captures the eager image and the image after exactly one detailed chunk; time spent waiting for screenshots is **not** used for the production timing. Tests can be selected by appending `bench`, `proof`, `missing` or `refused`.

The browser eager/detail clocks start at navigation and end after the corresponding draw, GPU completion when exposed by the canvas, and two animation frames. This is a presentation proxy, not a physical display measurement. Body bytes include HTML, modules, WASM, manifest and eager; the test host applies no HTTP content encoding. The eager body itself is the compressed pack range. Resource Timing transfer sizes are reported separately from these body counts. The browser orbit interval includes streaming; mean/P95 are animation-frame intervals, not synchronous GPU render times. The native orbit waits for GPU completion on every frame. Its eager clock starts at native entry; its first detail is drawn separately, then other initially visible chunks load before the 30-second orbit.

To combine the browser and native receipts, run the following from this directory. Supply the exact source revisions used to build the scene and renderer. The collector independently sorts every chunk, reconciles eager transfer bytes against the served files, compares the two PNGs and records both input hashes. It requires Pillow and NumPy, available in the repository's Python environment.

```sh
python tests/collect_metrics.py --data ../../build/twin --distribution results/distribution.json --browser results/browser --native results/native.json --scene-revision SCENE_COMMIT --renderer-revision RENDERER_COMMIT --output results/metrics.json
```

The offline Android host and its build instructions live in [android/](android/README.md). A desktop browser or native desktop benchmark does not measure phone performance.

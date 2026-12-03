# twinview browser API

Use the `twinview` package in an existing page, rather than mounting another map application.
It requires a dedicated HTML canvas whose CSS size the host controls. The module
does not take over navigation, alter the host page, or read a timetable.

```ts
import {attach, type RoomState} from './twinview.js';

const renderer = await attach(canvas, {
  manifestUrl: './data/manifest.json',
  packUrl: './data/twin.pack',
});
const sync = () => {
  const {lng, lat} = map.getCenter();
  renderer.setCamera({
    center: [lng, lat], zoom: map.getZoom(),
    bearing: map.getBearing(), pitch: map.getPitch(),
  });
};
map.on('move', sync);
sync();

renderer.setTime(new Date());
renderer.setRoomStates(new Map<string, RoomState>([['仙林/教3-601', 'free']]));
renderer.setHighlight('仙林/教3-601');

const p = renderer.project([118.93, 32.11, 15]);
if (p) drawLabel(p.x, p.y); // CSS pixels local to the canvas
canvas.addEventListener('click', e => {
  const rect = canvas.getBoundingClientRect();
  const {building, room} = renderer.pick(e.clientX - rect.left, e.clientY - rect.top);
  showSelection(room ?? building);
});
const unsubscribe = renderer.onFrame(({fps, p95FrameMs, backend, chunksLoaded}) => {
  showPerformance(fps, p95FrameMs, backend, chunksLoaded);
});

// On unmount: map.off('move', sync); unsubscribe(); renderer.dispose();
```

- **Camera.** The API follows [MapLibre camera options](https://maplibre.org/maplibre-gl-js/docs/API/type-aliases/CameraOptions/):
  WGS84 `[longitude, latitude]`, continuous Mercator zoom (512 CSS pixels at
  zoom 0), clockwise bearing (90° puts east up), pitch 0° looking straight down
  (accepted through 85°). `setCamera` replaces all controls immediately; it does
  not animate, reset the viewer, or enqueue asynchronous camera work. A single
  render loop uses the latest camera, with at most one section in flight.
  Projection comparison assumes the same CSS viewport, default vertical field
  of view, zero padding/roll, Mercator with no terrain, and a view near the scene origin.
  Geometry is UTM; local scale and grid convergence are matched at the camera
  center, not globally reprojected. Expect small residual offsets, not an exact
  overlay. This is a separate opaque renderer, not a shared-context custom layer.
- **Coordinates.** `project([lng, lat, heightM])` uses metres above the local
  scene ground. Its results and the `pick(x, y)` inputs are CSS pixels in the
  canvas, not drawing-buffer pixels or page coordinates. Projected offscreen
  points may be outside the canvas; points behind it return null. Pick queries
  the most recently drawn view and can return null for either identity.
- **Rooms.** Canonical IDs are exposed in the typed `scene` identity list.
  Room picking/highlights only apply to geometry carrying an authored room
  index. A search result may still mark its authored plan location in the demo,
  without claiming interior geometry. The supplied map replaces all states:
  `lit` lights associated glass at night, `free` and `busy` tint it distinctly.
  Unknown room IDs are ignored. Unknown highlight IDs return false without
  changing selection, and null clears it. Status is host input, not inferred
  occupancy.
- **Presentation.** `attach` resolves after an eager frame before it schedules
  the palette and visible chunks. WebGPU is tried on a temporary surface so
  adapter/device failure leaves the caller's canvas available to WebGL2. No
  canvas is replaced, and there is no persistent copy. The fallback bundle loads
  only when needed. Caller canvases must not already have a conflicting context.
  A disposed canvas retains its browser context type; use a fresh canvas to
  change backend on a later attach. Stream errors appear in frame stats.
- **Transport.** Serve over HTTPS, or use localhost, with matching
  `njupt-twin/2` data. Eager, palette, and each chunk are independent raw deflate
  streams in the same pack. Each exact 206 addresses the compressed `offset` and
  `length`; the browser checks `raw_length` after its built-in
  `DecompressionStream("deflate-raw")`. A browser missing this decoder must be
  updated. There is no other format or decoder. Do not apply HTTP content
  encoding to the pack. If a static host ignores Range, the API can use a single
  exact complete 200 response of this same pack, capped at 32 MiB of wire bytes
  and cached only in memory. Invalid ranges, streams, and decoded lengths are
  rejected. Cross-origin hosts must allow CORS and expose Content-Range. No
  service worker or persistent cache is installed.

## Build the library and run the example

Install the Rust WebAssembly target, wasm-bindgen matching the lockfile, and
Binaryen. From the renderer checkout, build the library without a demo or data:

```sh
uv run --no-project python lab/wgpu/build-web.py --library-only --out /path/to/renderer
```

The output includes its ES module entry point, package metadata, TypeScript
declarations and both generated WASM variants (or the requested single variant).
Build the integration example from a pinned **twin** scene and its authored layers:

```sh
cd /path/to/twin
uv run python -m src.twin --out /path/to/scene
uv run python /path/to/lab/lab/wgpu/build-web.py \
  --scene-root /path/to/twin --scene-data /path/to/scene --scene-revision TWIN_SHA \
  --renderer-revision LAB_SHA --out /path/to/example --report /path/to/browser-bytes.json
node /path/to/lab/lab/wgpu/serve.mjs /path/to/example/data 8319 127.0.0.1 /path/to/example
```

Open `http://127.0.0.1:8319/`. Imports and demo URLs are relative. The example
uses the public API for labels, time, external search flight, picking, touch and
timing. On-screen room states are demo values, not live information.

The report gives the wire and decoded bytes of every pack section. First-screen
totals combine an identity eager range with either original page files or
gzip estimates for page files and manifest only. No HTTP compression or second
copy of the model is needed. Palette, detailed chunks and label JSON are excluded
from the eager path. The browser smoke test records real 206 body sizes separately
from Resource Timing transfer sizes (which include headers).
Frame timing is browser animation cadence, including streaming, not GPU time.

From `lab/wgpu`, run:

```sh
cargo test --locked --test contract
node tests/http-pack.mjs /path/to/scene
node --test tests/loader.mjs tests/preview.mjs tests/runtime.mjs
tsc --strict --module nodenext --moduleResolution nodenext --lib ES2022,DOM --noEmit tests/twinview-consumer.mts
node tests/preview-browser.mjs /path/to/chrome /path/to/example /path/to/review
```

The browser test can load an official MapLibre GL JS bundle via `MAPLIBRE_JS`
to compare actual ground projection in Chrome. Its portrait touch run is
desktop browser emulation, not a phone performance test.


## Interior layer handoff

Use a dedicated overlay canvas above the host map. Set `transparentSky: true`
at attach time to make the renderer's empty background transparent; actual
terrain, foliage, architecture and water remain opaque. It is false by default.

```ts
// Present an interior layer while keeping the remaining campus legible.
renderer.setHidden(['仙林/教3']);
renderer.setFlatten(0.14);
renderer.setFade(1);

// Returning to the exterior. Any transition is animated by the host.
renderer.setHidden([]);
renderer.setFlatten(1);
renderer.setFade(0);
renderer.setAppearance('auto');
```

Hidden canonical buildings are absent from coarse/detail, picking, shadows
and lake reflections. The list replaces the previous list; unknown IDs and
room IDs are ignored. Flatten and fade affect visible campus and tagged
context buildings, not terrain, foliage or water. Heights scale about each
building's base; a fully flat footprint can coincide with the ground. Fade
mixes building color toward the local authored ground tone up to 72%, without
making geometry translucent. The renderer does not animate setters. Changing
flatten or fade is a frame-uniform update and performs no mesh rebuild.

Appearance defaults to `auto` (specified time and solar elevation). Use
`light` or `dark` to force fixed day or night lighting. Those modes leave room
state and the specified time intact; switching back to auto uses that time.

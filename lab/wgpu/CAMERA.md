# `twinview` camera contract

Browser and native hosts of `twinview` use the same camera model, frustum, terrain query,
and transition sampler. No map library is required by the renderer.

## Browser

`attach(canvas, {manifestUrl, packUrl, camera, cameraLimits, interactive})`
presents the eager view before resolving. An initial partial `camera` and
optional `cameraLimits` therefore apply to the first frame. The previous
diagnostic demo keeps its own controls by opting out with `interactive:false`.

- Coordinates are WGS84 `[longitude, latitude]` degrees. Zoom is continuous,
  based on 512 CSS-pixel Mercator tiles. Bearing is clockwise from true north
  (90° places east at the top). Pitch is from the vertical (0° looks down).
  The pack is regional; the model accounts for UTM grid convergence but does
  not provide world wrapping or globe-scale rendering.
- `jumpTo` applies a partial update immediately. `easeTo` and `flyTo` take
  `duration` in milliseconds; 0 jumps, and `essential:true` bypasses the
  reduced-motion setting. Ease defaults to 500 ms. Fly defaults to the
  path-dependent duration of its smooth zoom/pan arc, `curve:1.42`; an
  explicit duration always takes precedence. The shortest bearing arc is
  used. `stop()` interrupts at the current view. `setCamera` is a direct
  setter for host-controlled poses, with no animation, queue, or fetch.
- Point-focus padding moves the optical center and is persistent on
  `jumpTo/easeTo/flyTo`; pass `padding:0` to reset. `cameraForBounds` computes a
  camera without moving the current view. It fits the ground surface inside
  the requested oblique rectangle using `pitch`, `bearing`, and `maxZoom`;
  its additional fit padding is baked into the returned center rather than
  persisted. A box that cannot fit returns `null`.
- `project([lng,lat,z])` uses height in metres relative to the **campus**
  datum, not ellipsoid height or metres above the nearest ground.
  `project([lng,lat])` samples the represented terrain/water.
  `unproject(x,y)` intersects those actual triangles; passing
  `heightM` instead intersects the requested datum plane. Sky and uncovered
  terrain return `null`; height is never fabricated in those queries.
  `groundHeight([lng,lat])` reports the highest represented land/water surface.
  The camera target uses the local zero plane only outside packed coverage.
- Projection and pointer positions are canvas-local CSS pixels, not device
  pixels or normalized values. `click` contains `{point:{x,y},lngLat,originalEvent}`
  for the last presented view; pass those coordinates to `pick` for an entity
  hit. `move` reports changed poses and `moveend` reports the end of the motion
  or its cancellation. `on` returns an unsubscribe function; `off` also works.
  `resize` takes a fresh viewport measurement before the next presentation.
- Mouse drag pans; right or Control drag rotates/tilts. Wheel zoom keeps the
  represented ground point under the pointer when there is one. One touch
  pans, two pinch/rotate, and two parallel vertical contacts tilt. Pan can
  coast when released with recent motion. `steer(turn,lean)` is a direct
  bearing/pitch delta in degrees for the host's orientation control.

The existing product consumer in `src/campus/map/scene.ts` uses 13.5..21 zoom and
0..72 pitch, capped to 44° for specific floor operations. Its floor and route
fit calls use asymmetric sheet padding; point focus uses persistent padding.
The supplied durations map directly: 1,050 ms with curve 1.3 for floors,
900 ms for point focus, 1,000 ms for routes, 800 ms for north/pitch reset,
and 650 ms for the orientation hint in `MapApp.tsx`. Height-aware label
placement replaces its screen-space height estimate. Labels and the
orientation control remain owned by the host.

## Native

`twinview::camera::CameraModel::from_scene(&scene)` borrows the immutable eager terrain.
Use `CameraPose::updated` and `CameraPose::steer` with a host's
`CameraLimits`, then `model.scene_camera(&pose, viewport)` for either GPU
backend. `Viewport` distinguishes UI pixels (`width/height`) from physical
framebuffer dimensions (`render_width/render_height`).
`model.anchored(&from, &to, viewport, before, after)` applies a gesture's
requested pose while keeping a real surface point fixed under or moving with
the pointer. `CameraTransition::with_viewport` takes an optional duration,
and `.at(elapsed_ms)` is independent of the host clock. Apply host limits to
sampled poses as well as endpoints. Projection, fitting, and ray queries do
not require a surface or GPU.

## Checks

From `lab/wgpu`, run `node --test tests/camera-runtime.mjs` for browser state
and inputs. `cargo test --test camera` exercises the shared lens and a synthetic
negative slope. With a terrain-enabled v2 pack, set `CAMERA_TWIN_PACK_DIR`
and use `cargo test --test camera -- --include-ignored` to also exercise real
water, negative ground, and detail culling. Build the library with
`python build-web.py --library-only --out <sdk>`, then use
`node tests/camera-browser.mjs <chrome> <sdk> <terrain-dir> <out>` for the
serial WebGPU/WebGL2 browser replay. It saves hashes, measured projection
errors, and screenshots. The replay's touch input is desktop emulation, not
a physical phone or an Android-native acceptance run.

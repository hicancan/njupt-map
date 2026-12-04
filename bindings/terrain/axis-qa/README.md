# Central axis ground acceptance

This is an independent, pre-candidate protocol. An authored shape, an offline height sampler or a passing unit test is not proof that the shipped mesh or the walking controller agrees. Evidence applies only to the exact map, compiler and renderer revisions tested.

* **Views.** The first three poses are relative to the baseline grade at the public south gate, east avenue, and south approach to the library. Their geodetic locations respectively are 118.9262688/32.1084656, 118.9264070/32.1105905, 118.9263984/32.1132949; eyes are 1.65 m above the original unadorned grade. The fourth pose is a fixed high oblique of the campus and surrounding relief. These are navigation views, **not** photogrammetry. Baseline positions/quaternions/viewport are immutable. Render generated geometry only; do not publish photographic references.
* **Source and precision.** Check coverage of the full campus and named nearby ridges, source license/attribution, tile checksums, native posting, vertical reference/offset and nodata policy. DEM agreement measures agreement with a surface model; it does not prove surveyed ground elevation or the height of a curb. Where dry-built grade deliberately departs from the DSM, require an authored trace, and report the displacements separately.
* **Buildings and road.** Inspect actual packed ground against actual shell/plinth geometry around each central-axis building, regularly spaced every 2 m and at corners, recording largest positive gap and negative cut, building, position and material. For a road cross-section every 5 m and at grade transitions, sample both edges and center; distinguish crossfall, intentional steps/curbs/bridges, rough terrain interpolation, unexpected voids and terrain poking through the road. Projection or polygon overlap alone cannot establish 3-D support. Use matching legal street/control observations for accuracy; density alone is not accuracy.
* **Surfaces and water.** Check original footprint and punched holes against packed faces, both positive area repeated in one surface role and dry faces in the wet interior, level lake surface and crest contact, and seam differences across 256 m tiles and across near/far LOD. Allow 2 cm for signed packed-vertex quantization; do not use this tolerance to imply centimeters of real-world positional precision.
* **Walk.** Use the actual public outdoor route from the south-gate target to a library entrance. Require gate initialization to be supported, motion along the full path without teleporting or stepping through a closed shell, and a stable finish at or inside the correct entrance threshold. Log maximum step/slope, first blocker and position. A plot of the route is not a successful walk. Do not infer wheelchair suitability from an unmeasured ramp.
* **Screens / cost.** Produce four frozen-view images for base and candidate. For empty or corrupted frames report a failure, not a hash match. Record native backend, resolution, elapsed drawing time, max RSS, compressed eager/palette/chunk sizes and total pack. Process RSS is not GPU memory. A local pack size is not a browser network trace; native software execution is not a three-device launch signoff.
* **Result.** A lane can be signed only when the required source, geometry, images, budgets and integration checks have receipts on exact remote commits. Missing evidence remains pending, including unidentified real hardware. Stage tests do not imply the complete world is delivered.

## Rebuild baseline

Start with the commits recorded in `protocol.json`; no global compiler installed from an unrelated revision. All test or render work is local/offline after fetching dependencies.

```sh
cd njupt-map
uv sync --frozen
uv run --frozen python -m src.twin --out build/axis-base
uv run --frozen python -m unittest tests.test_twin_terrain
uv run --frozen python bindings/terrain/audit_bank.py build/axis-base
cd ../twinview
cargo build --release --locked --bin render
for camera in ../njupt-map/bindings/terrain/axis-qa/cameras/*.json; do
  target/release/render --data ../njupt-map/build/axis-base --time 2026-06-21T12:00:00+08:00 --grade normal --camera "$camera" --out "$(basename "$camera" .json).png"
done
/usr/bin/time -v target/release/render --data ../njupt-map/build/axis-base --time 2026-06-21T12:00:00+08:00 --grade normal --bench --width 960 --height 540
```

## Independent packed and walking probes

These helpers report observations, including failures. A program exiting successfully does **not** mean the route passed: check the literal `phase.phase == "arrived"`, terminal XY and Z, and the missing support intervals.

```sh
# Run in a separate clean njupt-map checkout. DATA is an actual {manifest.json,twin.pack} directory.
Q=bindings/terrain/axis-qa
uv run --frozen python -m unittest discover -s "$Q" -p test_probes.py
uv run --frozen python -m src.map.build_authored --output build/axis-authored
uv run --frozen python "$Q/pair_walk_world.py" ../studev/scripts/data/digest.ts build/axis-authored map/layers build/axis-stage
uv run --frozen python "$Q/scene_probe.py" "$DATA" --graph build/axis-stage/network.json
uv run --frozen python "$Q/check_hills.py" "$DATA" "$GLO30_N32E118"
uv run --frozen python "$Q/check_water.py" . "$DATA"
# Independent source match exactly against each archived feature; GEO_A and GEO_B are the respective map checkouts.
uv run --frozen python "$Q/check_cover.py" "$GEO_A" "$GEO_B" "$PACK_A" "$PACK_B"
```

Only existing StuDev map-normalization functions are executed on authored input, with the zero external room-facts used by stageMapSpace. Pinned data-contract source: studev `1536fe89716f58c9621eecff2511ca42136d0d9b`, `scripts/data/digest.ts` SHA-256 `36c2900829c19e66ede4e6bdf0b8900bdd2ef9765cd1694db099a702fbcdbe82`; Node 24 with TypeScript erasure. No UI is modified. This does not test the deployment wrapper or build the app.

```sh
# Isolated checked-out copies of the kernels (versions in protocol.json).
mkdir -p ../wayfind/core/examples ../twinview/examples
cp "$Q/wayfind-route.rs" ../wayfind/core/examples/axis_route_check.rs
cp "$Q/walk-replay.rs" ../twinview/examples/axis_walk_check.rs
(cd ../wayfind && cargo build --locked --release --example axis_route_check)
(cd ../twinview && cargo build --locked --release --example axis_walk_check)
../wayfind/target/release/examples/axis_route_check build/axis-stage/network.json 仙林/南门 仙林/图书馆 > build/axis-route.json
uv run --frozen python "$Q/gate_prefix.py" build/axis-route.json . > build/gate-main-road.json
W=../twinview/target/release/examples/axis_walk_check
"$W" "$DATA" build/axis-stage build/gate-main-road.json
"$W" "$DATA" build/axis-stage build/axis-route.json
uv run --frozen python "$Q/check_contacts.py" "$DATA" build/axis-route.json
# A positioned sample to/from the measured library west platform, not through a presumed door.
"$W" "$DATA" build/axis-stage --line '[[49.959,-193.471397],[66.859,-193.471397]]'
```

The main-road gate is the **end of the first full named pedestrian edge**, 仙林/way/0457 (鼎新大道): a 65.423 m prefix from the south-gate routing target. The full, independently routed gate-to-library check is 617.16 m on this graph; all 36 guide points are retained. There is no restart or teleport. Frozen cut cases never replace a full route. 60 Hz, default body radius 0.24 m, maximum physical step 0.18 m and maximum grade 0.78. A plaza label 16.79 m away is **not** a spawn position. An approach to a public entrance is not evidence of crossing a door into the interior.

The mountain check loads the actual binary triangles. It uses the complete archived geometries for west 丁山 (OSM relation 3694559), east 羊山公园 (way 1390010005), and the **different**, on-campus 鼎山 (way 224938414). It reports area by material rather than counting a park bbox; checks sample at 30 m intervals against the original Copernicus GLO-30 GeoTIFF. OSM polygons are named feature footprints, not geological divides. The DSM includes trees and buildings, not a bare-earth or survey reference. Please preserve the source ODbL and Copernicus attribution supplied with the map.

When revising a candidate, keep an immutable copy of the tested pack or an input commit plus its recorded output hash. Do not relabel historical results with a moving branch, a current release, or a live graph. The first shipped `map-v1.0.0` graph and `8b75058`'s rebuilt graph are not byte-identical. Use the latter when pairing this baseline. The two normalized model/entity files did match the sampled publication byte-for-byte. For every substantive patch rerun author tests, the physical replay, source checks and the same four frozen GPU views, preserving their JSON and PNGs outside the shipping manifest.

A separate terrain-only line-of-sight cross-check uses the four source TIFFs and the public route, without consuming the author's GDAL result, selected tile mask, or prebaked heights: `uv run --frozen python "$Q/check_views.py" "$DATA" build/axis-route.json /path/to/GLO30/*.tif`. This checks the gate, middle approach and library from conservative eye elevations, with 2° azimuth and 32 m radial spacing to the far frustum corner; it also measures actual area-weighted triangle size by camera-centred range band. Coverage of this finite sample does not certify all poses or replace the named park-area and uncertain-water checks. The library endpoint at [118.9267673, 32.1135191] is registered entrance/02, not the independently tested western exterior staircase.

`check_shores.py MAP DATA` independently pairs emitted wet/dry faces on normals at 11 m intervals; reports ambiguous-source exclusions and distances to actual dry ground instead of inventing a water level or a bank. `check_entry_faces.py MAP DATA` distinguishes the retained, truly authored canopy from the retired staircase box, and checks the transmitted vertical skirt against the **transmitted exterior dry face 30 mm outside it** along both sides. It is neither a passage through the glass frontage nor a ground survey.

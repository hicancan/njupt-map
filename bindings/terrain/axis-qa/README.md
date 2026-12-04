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

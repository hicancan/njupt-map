# Covered grade: South Gate

The authored through-opening under the South Gate colonnade already supplies
the dry horizontal extent and grade envelope (−17.00 to −16.75 m relative to
the campus datum). Its building seating datum is not the datum of the walking
surface beneath it. Previously the one-metre world raster used −19 m for both
through lanes under the canopy and returned to −17 m immediately outside it.
The map terrain did not have this artificial two-metre trench.

The normal production build now feeds declared through passages into the
existing finished-grade overlay. Only the dry supported opening and the
local shoulder under the same model footprint are eligible. The building
columns and roofs retain their original identity, height, and backing grade.
Wet surfaces, sports and actual mapped steps are excluded; existing piers
retain clearance blockers. Newly steep edges between two clear surfaces
fail the build, and visual anchors may not be buried. The overlay preserves
base materials: whole unpainted nodes retain their original material and
only fractional tops need a node box. The broader DEM and true grade controls
are not edited.

Regression check: `python -m pytest tests/test_world_source_fidelity.py`.
In a fresh headless world started at the south spawn, use ordinary forward and
backward walking along x=49 from northing −811 to −700 and back, with no jump,
flight or teleport. Check the entire route and both threshold edges, not just
headroom in the covered middle. The world and twin use the same source
declaration; this alone is not a survey of campus grades or photo-pose acceptance.

## Library approach

When a build contains the authored exterior stair recipe, that same
finished-surface planner reads the packed toe/clearance rather than
reconstructing the stair. The sole source for the approach limits is the
mapped entry and adjoining apron. Its overlay is disjoint from the stairs;
existing features and vertical curb boundaries remain protected.

The two reported catches were different: x27→28 was an abrupt metre in
the original quantized lawn despite 7 mm of source grade; x50 on the return
was an at-grade rim above the valid stair foot. The corrected central route
passes both in the actual browser game without jumping or flying. In the
software-cloud integration dry run, along x23.00 → 66.20 → 19.13, feet
went −15.50 → −10.28 → −15.50 m. The test fixture begins on the
approach, not at the public spawn. The screenshot and blind comparison are
separate from this physical pass; do not claim mobile performance.

Reproduce against the authored stair adapter first: configure its existing
build option together with the documented Wenyuan Road finished-grade
experiment, then walk both ways from the west lawn past the true 36 treads.
Adding the library plane did not regenerate any of the 1,770 already
accepted / separately reviewed gate and road caps, or any authored stair
support box. The exact integration sample SHA-256 was
`c80b30d7093ca8b07334763ca7f3729b83d6f8f1223b6012a7d509c420bd1d12`.

### Reproduce this exact source

From this review branch, with the pinned Minetest Game checkout:

```sh
python -m src.world --exterior-steps \
  --finished-grade experiments/finished-grade/gate-v2.json \
  --mtg "$MINETEST_GAME" --output build/library-replay
python -m pytest -q tests/test_world_entry_approach.py
python experiments/finished-grade/replay_library.py --back \
  --www "$LUANTI_WASM_WWW" --chrome "$CHROME" \
  --pack build/library-replay/world.pack --out build/library-route
```

The replay overlay only positions the initial diagnostic player at the
west lawn; the ascent and the reverse walk thereafter are keyboard input
without player-physics overrides. Inspect `receipt.json` and `console.log`
in the replay output. The checked summary is
[`library-receipt.json`](../experiments/finished-grade/library-receipt.json);
no reference photo or panorama is included.

### Forecourt visual follow-up (not approved)

The first playable library screenshot exposed a separate defect: the
corrected middle crossed normally, but a narrow lower strip looked like a
trench in one continuous plaza. Keep that earlier receipt pinned to its
exact package; it does not sign the approach layout. The next candidate
uses the existing shared forecourt rails and paved surface, not the width
of a navigation line. Across the same wide west-front field, use a shared
lower lateral grade limit and stable anchors rather than individual
one-metre cures. That limit did not guarantee a smooth-looking plaza. In
clean, same-camera Luanti frames, the new grade removes the long channel
but creates zig-zag edges across both paved wings. It looks terraced in
a place that should read as one forecourt. Hold for visual refinement.

The new pack separately passed a real W/S round trip: x23.00 at −15.50 m,
x65.56 at −10.28 m on the stair landing, then back across the lawn to
x9.27 at −15.50 m. No jump, sneak, flight or engine errors. The ground
archive preserved every one of the 1,770 South Gate and Wenyuan caps,
retained 62 road-paint masks in the replacement surfaces, and left the
stair geometry, vegetation and other layout unchanged. Client hardware
performance and a matched real-photo pose were not tested.

The exact package and screenshots are identified by their hashes in
[`library-forecourt-receipt.json`](../experiments/finished-grade/library-forecourt-receipt.json).
No reference photo or screenshots are committed. Build the narrow
comparison from `fed1193` and the wide comparison from `ace93e4`,
using the same build arguments above; pass `--photo` instead of `--back`
to produce a clean diagnostic view from the same raised game camera.
`audit_library.py NARROW_PACK WIDE_PACK PRE_LIBRARY_PACK` independently
checks archive entries, painting and lateral grades.

### Continuous forecourt surface

The continuous candidate takes its mesh and quarter-metre collision boxes
from one set of shared vertices on the existing graded field. This changes
representation, not the authored forecourt outline or the 36 rainbow
treads. Where a dry boundary meets conflicting existing ground heights,
the planner preserves the previously supported cap instead of creating a
larger lip. The 1,770 previously checked South Gate and Wenyuan caps and all
stair geometry remain unchanged. No panorama bindings were edited.

Rebuild using the same `--exterior-steps` and `--finished-grade` arguments
above. Against the simple wide predecessor and the pre-library grade pack:

```sh
python experiments/finished-grade/audit_library_continuous.py \
  WIDE_PACK CONTINUOUS_PACK PRE_LIBRARY_PACK
```

The audit checks actual archive files, equal paint masks, every affected
dry seam, and mesh height versus local quarter-node collision. The diagonal
between shared corner vertices is the same on render and physics. The
engine uses the two triangles directly for the surface and derives each
quarter-box height from its centre, so an edge no longer looks like a flight
of tiny metre-wide slabs. Roof/facade, separate courtyard features and
device performance remain outside the scope of this correction.

The [continuous forecourt receipt](../experiments/finished-grade/library-continuous-receipt.json)
locks the measured pack and two screenshot pairs: against the public
world-v1.0.2 bytes, and against the rejected wide precursor. No reference
media or screenshots are committed. The real W/S cloud replay crossed the
west lawn, reached the landing and walked back across its starting point
without jumping. It is not a full world, public spawn, or mobile signoff.
The exact package was staged with the pinned P17 engine and bridge as a
local rehearsal only; its asset file total is not a measured download.

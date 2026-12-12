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

# Shared road-marking material

The observed stripe dimensions, stations and anchor remain in
`twin/landscape/road-markings.json`. The canonical vocabulary material ID is
`road-marking-white`; its color is authored once in
`twin/vocabulary/materials.json`. World looks it up in both its legacy thin ink
overlay and its fractional-height cap texture. Both paths still use the
existing ink channel and masks; because that channel is not per-feature, the
same unchanged pigment remains on other legacy facility linework. No schema
or grade was changed.

## Remaining Twinview integration

Pinned `twinview-compile@915fd70` does not read `road-markings.json`.
`road_profiles.plan_roads` treats the crossing as a routing vertex, not a
stripe face, and `compile_scene` has no overlay callback. `ground.surfaces`
is for layered fills with generic z lift; the furniture path is not a
crosswalk authoring contract. Neither is an acceptable substitute.

An internal compiler change can read the existing recipe and anchor points,
use the same station-to-rectangle math (prefer moving the pure geometry
function into the shared compile package instead of copying it), cut each
stripe to the exact road owner and paint it on that owner's draped profile.
Emit the material ID in the rendered mesh, not a second RGB literal, and
keep it out of the walkable support topology. Re-pin the matching compiler
commit, test the material in decoded triangles and verify zero deviation in
the owned ground fabric. No new author-facing recipe fields are needed to
support the current single pigment. Until this is integrated, Twinview does
not show these measured stripes.

The targeted published-mesh probe intentionally rejects the current compiler
output (85/85 asphalt centres, 0/85 paint centres):

```sh
uv run --locked python -m src.twin.road_paint_audit build/twin --baseline /path/to/unchanged-twin
```

A candidate must carry visible mesh faces assigned to the shared ID at the
85 authored stations; not just the fact that the palette contains the name.
Nearby overspray, detachment from the asphalt and movement of the measured
asphalt surface are separate failures. Re-run actual walking independently.

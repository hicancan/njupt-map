# South entrance: photographed road paint versus ground truth

The Wenyuan Road junction (`xl_gro_nm`) and the campus-side gate square
(`xl_gro_nmgc`) are different cameras. In the former, cube f looks toward three
flagpoles beyond a grey paved apron with muted reddish grid bands; l/r show
spherical bollards between the stone apron and asphalt. Face b shows a long
pedestrian crossing across the campus driveway, **parallel to Wenyuan Road**.
It is not 85 traffic lanes. Further crossings turn across the municipal roadway.
In the square, f instead shows grey slabs and dark transverse bands under the
gate beam; b faces the two small gatehouses across a grid of paving. The pale
apron, its different inlay bands, hedge edges, and bollards are not fixed by
adding white paint. Tree types, permissions, curb rise, accessible ramps and
a precise surveyed road/sidewalk width do not follow from these views.

## Independently anchored crossing

Source: the campus-owner's tour (catalogue `observations/panoramas/scenes.json`).
Use `python -m src.acquire.panorama xl_air_nanmen xl_gro_nm xl_gro_nmgc` to
fetch, not commit, the faces. The frozen nadir face SHA-256 and ground control
picks are in `gate-road-controls.json`. The raw f/l/r/b checksums for the
Wenyuan ground scene are also recorded in the comparison tool's camera
receipt; source pixels are not baked into the pack.

In `xl_air_nanmen/d.jpg` the lawn and basin rims, both outer verges, and all
stripe centres can be identified. An affine fit to the eight corners of the
central lawn/basin has 0.29 m RMS. Eight independent outer verge corners not
used to fit give 1.53 m RMS, max 2.37 m. These are *map/photograph agreement*
on this local plane, not absolute accuracy, a ground-camera intersection
residual, or proof that the rest of the image is orthographic. Roofs, trees
and flag tops cannot be read back as ground coordinates by this transform.

The sampled longitudinal brightness series has 85 separated stripes;
first-to-last centre about 81 m, median pitch 0.96 m. Median observed paint
width is 0.45 m; transverse bar span is 4.02 m (P10–90 3.97–4.08 m).
Source registration uncertainty is much larger than rounding of the recipe.
Preserve the station ratios; a paint interval is not an extra way or a claim
of a traversable gap in a planted or wet surface.

`twin/landscape/road-markings.json` contains only two offsets from an authored
place (metres east/north), normalized stations and dimensions. The existing
sub-metre non-solid facility renderer paints only already-dry, non-building
asphalt. It imports neither these bindings nor the photos. No change to
collision, roadway width, grade, routing, or dry/wet classes is authorized by
this paint recipe. A later source must explicitly update the recipe if new
markings move.

## Reproduce

From the checkout, with the project Python environment:

```sh
python -m bindings.panoramas.register_gate_road
python -m bindings.panoramas.survey_gate_paint
python -m bindings.panoramas.survey_gate_paint --recipe | diff - twin/landscape/road-markings.json
python -m src.world.build --mtg "$MTG"
python -m src.world.audit --pack build/world/world.pack --output build/world/audit
python -m bindings.panoramas.check_gate_paint_pack "$BEFORE" build/world/world.pack
python -m pytest -q tests/test_observed_road_paint.py tests/test_world*.py
```

The readback comparison requires an otherwise identical pre-marking pack. In
the initial pair, 1,570 archive members were identical except `facilities.json`.
It reads all 85 stripes in 360 formerly empty **air** nodes above asphalt:
2,353 quarter-metre squares, no removed/overwritten existing facility and no
changed column. It rejects off-strip paint independently of the rasterizer.
This proves pack contents, not visual likeness; see the frozen same-pose
122°/5° and 180°/10° photographed/browser comparisons. The candidate adds an
obvious zebra where the old pack had none. In the rear view a pre-existing
metre-scale terrace breaks the stripe run near screen x=600 (960px frame),
while the real zebra is continuous. The stone apron and bollards are also
still absent. Do not call the whole road or plaza accepted.

## What makes the apparent “curb” in the rear photo comparison?

Run `python -m bindings.panoramas.profile_gate_grade --pack build/world/world.pack`.
On the 81.299 m stripe-centre axis, all 99 distinct one-metre cells are inside
the triangulation. Relative to the 33.5 m model datum the continuous surface
ranges from −16.7444 to −16.3917 m (a maximum adjacent difference of 0.0111 m).
At stations 44.1–44.8 m, consecutive cells (58,−893) and (58,−894) go from
−16.50277 to −16.49444 m. Their packed heights are respectively −17 and −16.
All 99 agree with nearest-integer rounding, none contains water or a building.
That precise jump is **8.33 mm in the interpolant, 1 m in the engine**, not
a measured physical curb or evidence for a stair. The closest source point
to the latter cell is still 92.22 m away; the interpolant is not a survey.

**Suggested next contract (not implemented here).** Preserve canonical
ground class plus a versioned fractional *finished surface* grade separately
from the full-voxel body, with explicit measured curb/step breaks only where
independently observed. E.g. calculate integer eighths of a metre from the
same continuous grade (quarter-voxel may suffice only if walking and screenshots
pass). For a top in engine coordinates `h`, make `floor(h−0.5)` the highest
complete solid voxel and fill only the remainder of the cell above it with a
matching rendered **and collision** nodebox/slope. Dry crossings, paint and
bollards must all use that same surface query; thin paint on residual-height
cells must share the surface renderer, not silently collide or consume the
same node slot. A decorative mesh alone cannot make the stair walkable.

Keep existing lake beds/water, unknown wet areas, indoor floors, building
foundations and explicit steps untouched. Reject unjoined transitions at the
edges of any new domain instead of flattening the whole approach. Require
both crossing directions on foot, a dry/wet and entrance boundary check,
apron/bollard ground contacts, the original same-pose comparisons including
the 180° sight line, and whole-campus regression before enabling broadly.

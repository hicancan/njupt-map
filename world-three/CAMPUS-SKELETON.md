# Campus skeleton, v0.2.0 first delivery

This is the geometry-first campus preview, not a hand-modelled campus.
It preserves the six appearance GLBs and the startup ground / pool
collision from v0.1.2 by exact member hash. Outside that core, use
the locked World grid and authored map layers for the whole Xianlin
campus; use the 477 building forms in the separately pinned map-main
snapshot. The five extra administrative forms in the old preview's
branch are not extra campus buildings. A map form is not a building count.

## Sequence

1. Full campus ground and streamed building skeleton. Mark hand-modelled
   GLBs separately; carry the old appearance intact where it replaces
   a form. This is the first-loadable package.
2. Validate floor/window band readability and add/validate the full
   vegetation instances and material passes, independently of first load.
3. Replace individual skeletons with observed authored buildings, without
   changing unrelated tiles. Keep hand-model review and map geometry
   provenance separate.

## Runtime handoff

`manifest.context` remains the original startup terrain and is the only
required terrain request before first frame. `terrain.bounds` is the
outer world extent and `terrain.starterBounds` is the original support
extent. The existing `chunks` index has these roles:

| kind | payload | contract |
| --- | --- | --- |
| `terrain` | Existing mesh JSON, 128 m base grid | Fetch by distance. Only `support: true` faces contribute to player support; water does not. Never walk into a not-yet-resident tile. |
| `skeleton` | Existing mesh JSON for truth-derived forms | The v0.2.0 first pass is scenery, not a new navigation or room/collision contract. |
| `overview` | Visual-only coarse terrain and 117 simplified footprint silhouettes | Fetch only on entry to full-campus overview. Do not render together with overlapping near meshes in that view. Cannot support walking. |
| `authored` (in `models`) | The six original GLBs | Existing model and declared physical support rules; do not derive gate collision from its source SHA. |

The four public route starts are `south-gate`, `library`, `teaching-area` and
`meiyuan`. All are on the original support mesh; the new points were
checked for local dry and nearly level mesh support. They are not
calibrated photo or blind-review poses.

Use the existing digest check, nearest-first bounded requests and
incremental attach. Treat full-scene extent as framing, not as a request
to prefetch the campus. A runtime with the old monolithic-ground-only
collider is not a valid walking consumer beyond the starter rectangle.
Do not deploy this pack by itself with a runtime that binds gate collision
to the previous source SHA. A derived ground tile can be visually ready
before its walking collider is active. Verify the latter on a boundary.

## Deterministic packaging

From the exact pushed producer commit, use the pinned preview archive
and separately pinned `world-v1.0.26` release pack and dependencies:

```sh
python world-three/tools/build_campus_skeleton.py \
  --base world-three-pilot-v0.1.2.tar.gz --pack world.pack \
  --out build/world-three/campus/stage \
  --archive build/world-three/campus/world-three-pilot.tar.gz \
  --receipt build/world-three/campus/receipt.json
```

The source check also needs the map-main commit referenced by
`forms_source`. The builder verifies the source geometry snapshot,
the exact original archive, the exact World raster and the exact
building-form file; archive order, timestamps and metadata are fixed.
Run in two separate empty output directories and compare gzip bytes.
The receipt is build evidence, not a shipped asset. The consumer stages
only the named files with sizes and hashes matching the manifest, with
current limits of 512 members and 24,000,000 raw bytes. No reference
images, review items or evaluation cameras are introduced here.

On the independent detail branch, opt in to `--primary-bands`. It uses
authored storey heights when present and the existing storey layout
otherwise. Missing levels have no band. Longer exterior runs and at most
four leading edges where necessary get horizontal window bands and floor
lines; roof slabs, courtyards, exact footprints and all authored GLBs
are unchanged. These are generic skeleton guides, not observed windows.
The flag must not change startup ground, the coarse overview, or any
terrain tile. Local output is build evidence; the official fixed views
must be reproduced on the live /world/next consumer before appearance
sign-off.

The detail build's `--campus-trees` adds streamed `kind: "trees"` carriers
under `trees/`. Each is the same context envelope with no mesh groups or
positions, plus `tree_instances` containing a tile-local species dictionary
and `[east, north, up, height_m, crown_m, species_index]` rows. The height
uses the actual emitted terrain triangles. The starter's existing tree
records stay in its context; absent records are not redrawn by both routes.
Use the shared authored bark and foliage palette in `tree_materials`;
instance batches are visual only. Trees are separate from support and
must never delay the mandatory startup-terrain request.

## Teaching-area identity candidate

Add `--primary-bands --campus-trees --teaching-identity` to the campus
build command above. Use the exact candidate commit and pinned Blender
4.3.2 (executable digest in `tools/build_checkpoint.py`) and locked runtime tools (`npm ci --prefix world-three/runtime`). Do not swap in
an externally produced GLB: the campus builder compiles Teaching 2
from its author inputs, then writes the actual bounds, length and hash
to the manifest. It continues to use the same six model names and the
existing streaming contract.

- Teaching 2: retains the observed south recess, and extends the wing
  treatment from the mapped five storeys, stair cores and registered
  entrance. The added design marks which visible details are inferred.
- Teaching 3: single bays, pale piers and a lighter stair-glazing stack,
  with a canopy anchored to the mapped south entrance.
- Teaching 4: paired bays, broader grey piers and a dark blue
  stair-glazing stack, with a canopy anchored to the mapped north entrance.

The new wing elevations and recess details are not photo measurements.
For Teaching 3 and 4, see the existing source-backed attributes and
bounded design inferences in `authors/teaching_street.json` and the
corresponding per-building receipt. The roofs, ground, trees, gameplay
support and room circulation are outside this change. Use the same
fixed online views to compare after deployment; geometry checks and
local staging do not sign off the rendered result or device performance.

## Library approach and lake-side platform candidate

Use `--primary-bands --campus-trees --teaching-identity --library-approach`
to include the teaching-detail baseline and revised public Library start.
It looks from the paved approach toward the west entrance from below
the first riser. W1 and P4 remain fixed.

The original 36 risers already have paint metadata in the startup ground.
The runtime must apply it to the indicated riser faces, without painting
the stone treads or changing physical support. Check that the library
model arrives promptly from the farther public start.

Generic window bands do not apply to explicitly authored
`external-apron` forms. This preserves mapped footprints,
roof/slab elevations and water edges, and does not add collision.

# M1 South Gate — fixed outside regression, slice 1

Start from main `9be44a3`, separately merge the existing authoring baseline
`3a8e6d2`. The new model is restricted to the registered west guardhouse,
the low granite-and-brass name wall within `仙林/waters/003`, and the separate
raised pedestrian portal, which is carried by the Round Hall forms. The
comparison is an isolated fixture and does not change W1 / P4, the installed
pilot, the canonical footpath graph, deployments, or production collision.

## Provenance

- [Gate entities and observations](https://github.com/hicancan/njupt-map/commit/d8ce913),
  current corridor evidence at `54442302bbdc4b9982bcb38348958553acee4b88`.
  In the outside panorama, the black wall is low and separated from the high
  link by the whole plaza; the stone pool rim is thin and the west lodge
  has two heights and recessed blue glazing. The [inner panorama](https://campus.njupt.edu.cn/)
  shows separate roof fascias, silver-grey supports and dim ribbed soffits.
- Existing shared gatehouse, gate basin, soffit, join, roof sign and original
  material/glyph parameters are reused; nothing is baked from reference
  pixels. Coping width is a preliminary 0.20 m inward trim, not a surveyed
  dimension. Keep dry apron triangles separate from the pool. For this
  preview the packed wet recess is excluded from the grade filter's dry
  interpolation only at this pool; the canonical grade is not rewritten.
- The gate uses the mapped roof heights, eight mapped shaft plans, and the
  named middle opening. Cylindrical visual casings reuse those axes; unresolved
  intermediate/rear posts are not guessed. The diagnostic support manifest
  marks the water nonwalkable and does not infer a visitable guardhouse interior.
- Observation-signed `nmwai-p17-framing.json` from private photos
  `39a1e34`, viewport 960×540, unchanged optical center. This is known
  imagery for the nearest shaft rank, **not** an independent, all-gate
  holdout or a terrain signature. Reference is reprojected from the raw tiles
  to that exact eye/lens; older JPEG-based board files need not have identical
  RGB or PNG bytes. Legacy 1.0.26 is taken at the same world eye then rectified
  to the same rays, not matched by shifting the image. No references in this
  public author branch or in the scene pack.
- Round Hall and Teaching 1 behind the gate are still coarse mapped context;
  don't treat them as completed appearance. No new measured location for
  the alumni ding, or one-sided photos as approval of the rear facade.

## Rebuild and check

Use the pinned Blender 4.3.2 and the existing `world-three/runtime/package-lock.json`
(`npm ci --prefix world-three/runtime`). Use the unmodified 1.0.26
`world.pack` (SHA-256 `ab8dc0e35cd33a131b1f6cb2ad6cb44d9eab1676db806feb4539263198c16ca6`)
only for the frozen comparison grade, not voxel meshes. The camera file's
SHA-256 is validated separately.

```sh
python world-three/tools/build_south_gate.py --pack "$GATE_PACK" \
  --profile "$GATE_PROFILE" --out build/world-three/gate-a
python world-three/tools/build_south_gate.py --pack "$GATE_PACK" \
  --profile "$GATE_PROFILE" --out build/world-three/gate-b
diff -qr build/world-three/gate-a build/world-three/gate-b
python -m pytest -q world-three/truth tests/test_gateway_scene.py \
  tests/test_gatehouses.py tests/test_south_gate_lod.py
python world-three/tools/capture.py build/world-three/gate-a/stage --camera nmwai \
  --backend webgl2 --software --out build/world-three/gate-a/nmwai.png
```

The 121 gate centreline samples test dry TIN support and clearance for a
0.24 m radius, not controller walking or full-width route performance. Flat
pavement receives but needn't cast direct shadows in the Gate diagnostic;
the default M0 settings and the runtime line's global lighting are unchanged.

## Pool section correction (r2)

The continuous preview ground already consumed `ground + 0.5` (the cell's
top rather than its centre). The first Three wall and water were placed at
the unconverted authored water datum, one half metre too low for this
comparison ground. The Luanti 1.0.26 wall placement uses `level + 0.5` in
`src/world/landmarks.py`; its packed water cell at the feature is `-18`.
Fix the adapter at the point where it consumes the packed frame. Do not
shift the map's physical water datum, alter the front plane, scale the wall,
or lift the plaza. A non-raster, full-precision runtime must not blindly
apply this half-cell adjustment to elevation sources.

| Local ENU elevation, metres | r1 | r2 |
| --- | ---: | ---: |
| Authored pool datum / packed centre | -18.000 | -18.000 |
| Presented water and visible wall foot | -18.000 | -17.500 |
| Hidden wall mesh foot (0.14 m overlap) | -18.140 | -17.640 |
| Wall cap | -16.406 | -15.906 |
| Coping top | -16.420 | -16.420 |
| Adjacent dry plaza at witness sample | -16.500 | -16.500 |

Wall cap over the coping increases from 0.014 to 0.514 m. In the fixed
outside panorama, the cap is above the near rim, the front face stays visible,
and the exposed stone is roughly one tenth of the wall width. This supports
the existing wall aspect ratio and the vertical ordering, not a surveyed
absolute level; the camera certificate is for shaft bearings, not grading.
The r2 frame restores a visible strip of water in front of all six letters
and raises the wall relative to the same coping. It does not reproduce the
photo's exact ground projection, reflections, trees or flanking facades.

## Registered trees (r3)

Use the 50 registered point IDs in the same outside-fixture wedge and verify
them against the published 1.0.26 accepted anchors. Each original point
keeps its projected east/north, author height and crown diameter. Feet are
seated by the existing triangulated dry surface, not the cell centre, and
the pool and Gate solids are excluded before instancing. A fixture receipt
reports any skipped IDs and the cause. The crop includes a safety buffer;
50 is an instance count, not a claim that all are visible in the screenshot.
This pass does not add the 46 other legacy placements in the area derived
from road, shore, courtyard or green rules. Nor does it reidentify existing
trees from a species count for a different avenue. Tower proxies and their
materials, the terrain, both pool heights and the fixed eye are unchanged.

South Gate reuses the existing instanced twig and leaf atlas with
shape variations for registered ginkgo and willow. This does not promise
photographic species identification. The visual intent is to recover a
readable row of trees either side of the axis, keeping all gold characters
visible. The whole scene is still not signed: the flanking buildings still
need floor-line proxies and later an authored facade.

```sh
node world-three/runtime/check-gate-trees.mjs build/world-three/gate-a/stage
```

The runtime check confirms one wood and one leafy instance per registered
ID, every trunk seat against the dry triangles, and deterministic matrix and
geometry bytes. It is not a full route or phone-performance test.

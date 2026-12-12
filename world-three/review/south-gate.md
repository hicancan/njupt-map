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

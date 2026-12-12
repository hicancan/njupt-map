# Panorama registration handoff

The map and its elevations define world space. Register observations to that
space in this directory. The game and three-dimensional map read the same
registered camera poses and authored appearance; neither infers its own poses
or changes the appearance to compensate for a calibration error. Changes to
the producer/consumer contract require review before implementation.

## Xianlin checkpoint

- Source: `source-index.json` pins the source revision and XML digest. The private
  XML, photographs, panoramas and rendered comparison crops stay out of this
  repository.
- `aerial.json`: all seven poses reproduced. Five image-controlled stations:
  60 withheld corner residuals, horizontal median/max 2.04/11.26 m. Dingshan
  has a separate oblique check; the sports-venues aerial camera is label-only.
- `ground.json`: 56 scene IDs, 54 source rays, 36 scenes with at least one ray.
  Of these, 21 have one ray and 15 fail the independent cross-camera check.
  Twenty have no incoming ray. The 33 withheld spherical directions have
  median/max 4.47°/25.64°; horizontal ray discrepancy 44.58/168.92 m.
- One supported ground pose as of the incoming-ray audit: 文苑路路口,
  with five held-out bearing residuals at median/max 1.16°/3.79°.
  The other 55 are not consumable as full poses. A navigation link, a nearby
  camera, or a day/night title match does not authorize a pose transfer.
- Four aerial links to missing Xianlin source scenes were not silently
  redirected. Treat proposed aliases as unresolved until the pictures match.

## Huihui follow-up: Library West viewpoint

- [Library West intake](evidence/xl_gro__tushuguanxi-intake.md) and
  [diagnostic controls and holdouts](evidence/xl_gro__tushuguanxi-intake.json)
  are Huihui's pending field checks. Use the static
  `xl_gro__tushuguanxi` scene (double underscore), not the nearby dynamic
  camera. The constrained fit still has 7.384° independent holdout RMS.
  Collect independent hardscape and height controls before signing.
- This is not an accepted camera or a routing/layout change. Do not add it
  to the renderable views until the independent check passes.

## Resume without repeating work

1. Start from the published binding hashes and the source pin. Re-run
   `panorama_source --check`, `panorama_air --check`, and the panorama test
   suite only when inputs change or a batch is ready to publish.
2. Ground batches in progress: south gate/flagpoles, library sign, round
   building day/night, sports grounds, teaching buildings, administrative
   building/canteen. Use photo controls for position, heading and tilt; keep
   entire objects independent of the fit for release checks. Record conflicts
   and missing controls, while keeping them out of the accepted pose tier.
3. For each new signed pose, preserve the control hashes and angular residuals
   and confirm the current render-camera reader accepts exactly the signed poses.
   Regenerate the derived outputs, then commit only bindings for this task.
   Publish incremental reviews on `panorama-poses`; merge is separate.
4. Sanpailou follows Xianlin. The source has 50 ground scenes and four aerial
   scenes. Verify Sanpailou's own mapped reference geometry and elevation
   before doing metric intersections; do not reuse the Xianlin terrain.
   Video registration follows delivery of this task.

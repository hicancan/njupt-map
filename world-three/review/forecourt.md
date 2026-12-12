# P4 forecourt: isolated planting pass

The fixed P4 eye now sees overlapping crowns on its right, a nearer canopy
cropped by the top of the review strip, and two groups to the left. Gaps
between trunks frame the library corner. The open lawn still dominates the
left half. The site observation is closer and more oblique than the locked
eye; it does not license moving the trees, moving the camera or filling
the lawn. The nearest sprays are still angular when magnified.

Use `plantForecourt(scene, camera, ground.trees)` **only for P4** in the M0
capture harness, after loading ground and architecture. Omit it for the
control. Lock the light, timestamp, bake choice, context bytes and eye.
This module does not edit any other scene object. It is not the streaming
client: detail is assigned at capture time, not updated as a player moves.

* The source is `twin/landscape/forecourts.json`, checked by
  `world-three/truth/context.py` against the published 1.0.26 anchors. The
  24 points are rule-derived, **not** surveyed individuals or confirmed
  species. The rule selects camphor here. Source height/crown (m), count:
  9/6 × 7, 8/5 × 6, 7/4 × 7, 5/3 × 3, 4/3 × 1. No W1 trees or hedges
  are repurposed to fill P4.
* Each point supplies its exact ENU seat on the current grass triangle.
  The two meshes in each distance band share the same transforms. A
  tapered, forked trunk and finer branches support angled leaf sprays.
  The four cutouts are rasterized from original leaf shapes into one
  192 × 192 RGBA texture. No real image or whole-tree billboard is used.
* At P4: 19 near, 5 distal, 4 instanced meshes, 37,308 triangles before
  shadow passes. These are submission counts, **not** visible-tree counts
  or phone performance. The original 480 × 270 WebGL2 diagnostic, with
  non-antialiased ID colors, depth and alpha testing in crop [0,51,480,211],
  had 19 seats contributing at least one pixel, 16 at least ten pixels.
  This diagnostic is not a score for the later baked comparison.

After building the two-eye checkpoint, run:

```sh
node world-three/runtime/check-forecourt.mjs build/world-three/checkpoint/static
```

The check tests grass support within 1 mm, disjoint seats, unchanged
coordinates and dimensions, one trunk and one canopy per seat, actual
normalized crown height and radius, rejection of unsuitable low plants,
and repeatable generated buffers. Compare the printed model and matrix
digests separately. A re-triangulated grade can change a root elevation
without changing the plant model or the horizontal coordinates.

## Library south frontage — separate adult row (P4 only)

The original 24 anchors remain untouched. At the closer, calibrated
street view their large trees are behind the eye, and the row along the
library's south face is absent. The four additional broadleaf instances
are inferred from the older `xl_gro_tushuguanlukou/r` panorama, **not**
a present-day survey, and not a confirmed species. No image is embedded.

For each visible trunk, back-project the foot pixel with the calibrated
P4 profile (1280 × 720; fx = fy = 640, cx = 640, cy = 498.2353). Divide
the ray's east component by its north component. Intersect this bearing
from the fixed eye with the south edge of the mapped `仙林/greens/088`
strip, inset an assumed 0.6 m north into the grass. The absolute seat
height is always sampled on the actual compiled grass, **not** raised
to match the observed foot. The clip only constrains a bearing well;
a direct foot-depth solve on the sloping grade can land inside the
building. Do not use the building height or change the lens to fit trees.

| Tree | Foot px | Apex y; crown interval x (px) | East, north (m) | Height/width (m) | Foot residual px; m | Mesh width px |
|---|---|---|---|---|---|---|
| B | 544,523 | 305; 478–658 | 63.76, −255.04 | 7.5 / 5.75 | +16.9; 0.54 | 172 |
| C | 749,517 | 318; 672–827 | 73.48, −254.92 | 8.75 / 6.25 | +13.8; 0.57 | 148 |
| D | 830,514 | 355; 788–875 | 79.11, −254.85 | 8 / 4 | +12.9; 0.61 | 84 |
| E | 903,512 | 374; 859–962 | 85.62, −254.77 | 8 / 5 | +11.2; 0.60 | 94 |

B's foot is partly hidden by a car. D and E overlap other crowns; their
tips and widths are estimates. Solve height at the trunk's horizontal
position by projecting the vertical to the estimated tip. Approximate
diameter as the sum of horizontal distances from the trunk to the two
edge rays. Dimensions are rounded to 0.25 m, **not** accurate to 0.25 m:
allow roughly a metre for grade, pose and branch overlap, more for D/E.
Spacing is about 9.7, 5.6 and 6.5 m. On the fixed p10 ground the roots
project 11–17 px too low; this is the unreconciled grade/pose residual.
Mesh widths are projected bounds of the actual spray vertices **before**
alpha cutout, not visible-pixel counts. B reads left of the asymmetric
real crown; do not enlarge all four crowns to compensate for that.

The car-obscured west trunk near x365 would land on the walking axis if
treated as part of this row, and the trunk at x1015 is on the near side.
Neither is placed. The test checks all 28 seats including two new
instanced meshes (wood + sprays) sharing the existing material and atlas.
At the fixed near P4 eye the four add 13,376 plant triangles before
shadow passes; the original 24 are 22 near and 2 distant there. W1 is
excluded. The same W1 capture and projection were byte-identical.

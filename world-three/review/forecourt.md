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

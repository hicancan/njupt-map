# Meilan covered walk: author trials

Build the pinned truth extract before these runs, then from the map root:

```sh
blender -t 4 -b --factory-startup --python-exit-code 1 --python world-three/authors/bookshop_preview.py -- v1
```

The studio is a neutral ground card and directional light, not the interactive
campus. PNGs live only in `build/world-three/verify/`. Hashes identify the files
actually inspected, not a claim that CPU path tracing is portable. Use Blender
4.3.2, 960 × 540, vertical 72° for W1/R8, seed 406, 12 samples without
denoising. W1 uses the exact eye in the truth extract at twice the original
pixel dimensions. R8 is an additional detail view. Fold and walk are inspection
angles only. None substitutes for a live renderer shot or a walk test.

**Observation boundary.** See `bindings/world/south-shops/review-126.md`.
The two historical observations are different moments in one approach, not
two independent views. They show a low stepped pale brow above broad side
windows, thick piers on low sills, a narrow turn into a deep covered walk,
a separate short-sided lightbox with red lower rim, and a blue front with a
dark central split. The adjacent opening recedes under the canopy. The real
frontal and oblique views are closer and more lateral than W1. No matched
orthographic flank, present-day tenancy or measured shop dimensions are
available. No readable names, photo materials or inferred tenant data.
The row is bounded by eight existing apron runs (26 m north-south span),
with five detached supports, an occupied sill at +0.15 m, 1.76–2.34 m
setbacks and a 3.20 m overall height. Joinery and sign thickness are author
estimates. The six-storey backdrop follows the Meiyuan 1 forms and classic
family profile. Its appearance has no independent identification in these
shots.

## v1: direct assembly

At W1 the rear building now has shaded alcoves and the narrow front has a
distinct red trim above blue panels. At R8 the trims hang below the white
edge, and the soffit lamps are separate. But in the oblique and under-canopy
views several end panels are pitch black, inconsistent with the light stone
in the reference. Main suspect: co-planar end caps where the thin display
cheeks meet the outer returns. Next trial: separate only these surfaces.

```text
a2858292b105a56f7eaa079524b3ac1fa0c62615f4c76dc7c59fd307009b5567  v1-R8.png
641f407e901c2de572e50fde389eee26268b0ff42d4f65db5faa897af8ab77b3  v1-W1.png
74efb9c5f316dfbde64abadb062c9287abb1ec603a69485395769505d2cff4a1  v1-fold.png
ebbc9dbcdba8f9ea1287ea40c967cf996fe1448f0c755e316f509f375bb30f41  v1-walk.png
```

## v2: end-cap ownership only

Moved the unseen display cheeks behind the short return at each junction.
The black cutouts in W1 and R8 have become warm ceramic side walls; in
`fold` the return now has a pale sill and a dark glazed upper section. In
`walk` the near side remains shaded without going black. No movement of
the leading faces, supports or covered tread. The windows still read as
flat opaque navy, especially at W1; next test is the depth behind the panes.

```text
fae568d0a1004ffa4c52dd0074ab28e23d2762db595b2cd3cf615980e7fc900b  v2-R8.png
146498a6438eab4860c222196b367de3f3c82c2c3e6d8906a51c6d400bbdff58  v2-W1.png
7841fdc05f800a19a28487a40fb5b36760a94edeba5c9acdb7c4b90d93954503  v2-fold.png
1e6a2c2690be35bdb40bd01083fed7167a51355e387ca1a91c07aaebcfc16601  v2-walk.png
```

## v3: open up the glazing

The visual issue was a dark blue rear plane almost touching the read of the
pane in W1. The transom now stays dark, with clear glazing, a pale recessed
counter, a restrained stationery display and a warm internal strip behind it.
R8 and `fold` now separate the two entrance leaves and short lightbox end;
the long glass on the approach reads as openings with real sills rather
than blue shutters. The oblique study still shows the stepped outside edge
and very little continuity of the undercroft. The neutral studio is not an
evaluation of foreground ground cover.

Measured colours, **not** texture inputs: manual swatches in the unlabelled
near historical frame (640×292, [left,top,right,bottom) px) have median RGB
(215,56,40) at [347,133,379,148) for the lower band, (228,222,210) at
[320,121,343,136) for the sign face and (0,125,206) at [352,170,365,182)
for the saturated blue panel. The visible band at column 385 is 23 px;
the frame cuts off parts of the sign, so its absolute height cannot be
measured. The approach window at [522,115,592,148) reads (47,54,57) in
shade, the sill at [342,253,361,265) reads (113,125,134). These are
compressed colour observations under unknown lighting, not measured PBR
albedos. The materials are drawn procedurally or taken from the vocabulary.

```text
45cc4a85918cc5df1b2345b7a1669b208f7cdce03cc1379274bce4d950f2405f  v3-W1.png
62f2c4863f18cb336f98e1a9f79f95e698292b5b16fa091de4a78e21c0b234a9  v3-R8.png
a2367d67113a4f0bf512b61c249adb27178b4dade931061c8cc0f804edd06c9b  v3-fold.png
a87fa2ef5429c5043725398b5a218a30f6587f09be86d6109dd878fc5587b51d  v3-walk.png
```

## v4: span the outer column stations

The historical approach has a long pale soffit crossing successive piers.
At W1 the previous row carried every metre-cell change in the ground plan
up to the top edge, making the connected slab look like eight small roofs.
The one change is to span the **upper slab, reveal and coping** from one
outside support station to the next. The lower stepped brows over the
windows, separate sign, opaque returns, columns, windows, ground, route,
elevations and materials have not moved.

The grade footprint remains exactly the union of the eight rectangles,
112.0 m². The top still has the same EN bounds. Its projected area is
123.5 m²: the extra 11.5 m² cover 8.765 m² of the authored paved apron plus
2.735 m² of enclosed apron/row seams. No route centre line intersects that
added cover. The largest projection beyond the stepped tread is 1.143 m,
a design interpolation between the original supports, **not** a measurement
from the historical frames. Five outer piers still fall inside the cover.

At W1 the pale outer line now reads continuously; in the close fold, the
rectangular red-trimmed box is separate below the slab instead of competing
with a notch in the roof. The lightbox and upper window now lie in deeper
shade; legibility under this edge remains a concern, especially in the
daylight diagnostic. No exposure, sun, position or camera override was used
to compensate. The distant W1 still cannot show the side-window returns as
clearly as the close oblique historical approach.

The local comparison used the preserved P17 daylight harness, SwiftShader
WebGL2, Chrome 151.0.7922.34, same sky/sun (2026-09-15 07:15 UTC) and
bake on. W1-pre reproduced the stored daylight image byte for byte. The
additional oblique camera uses the lighting diagnostic in tools/lighting.md.
Two independent 256², 128-sample exports gave identical 347,536-byte files
(28,540 triangles, two KTX2 images), 3,400 bytes below the corresponding
v3 baked file. These are isolated author checks, not scores or phone tests.

```text
3e7d4fab01e4d212c87a9858f7e39052c5521cdae60e37c6ca0f28542fbe295b  v4-W1.png
cab9cb83977249982d15867563425cdf2eab32dcc4e21b919eef9be11de09e86  v4-R8.png
46b3d91a256115a8d40071977df698c2fa7db1edefadc12a151d9b3318177104  v4-fold.png
5a50e53f23b27cb569c9cb8a7495a3e0afc313e79aa1764a2f66308377b0d055  v4-walk.png
ba4e1d36d69dad4aae0ebd55dd0188e0890cd0455627cef060370c04d439a38c  v4-pre-W1-daylight.png
45628468edf964c3f3917827ed28b20feaa8eecf8a5b1c9d16a8198df72f1a1a  v4-pre-W1-diag-daylight.png
9a556b9df1167c915e2dc6137155f73cedc4240eeb8decb5117646884cb8017c  v4-post-W1-daylight.png
49c21ff40cecb9ac419233b9a1aecde7f977cd59eee23df13c344513db35bc41  v4-post-W1-diag-daylight.png
208b6e12213dcd13d21bfaeb19874988b15ad39aebbaa8dc47aa9574e0842952  ../p17-v4/post.glb
```

## v5: give the single authored apron its stone finish

In the W1 daylight view the wall-to-camera distance was hard to read: most
of the lower frame was one unbroken swatch. BV11P4y1a7uC (01:07.7, 01:10.2,
01:11.8 and 01:18.5, around the two observations above) supports a light,
continuous hard forecourt with faint joints. The footage does **not**
establish slab dimensions, exact alignment, wear, or an ornament pattern.
Use the map's paving-grey finish, 600 mm square slabs with 8 mm joints and
up to 6% aggregate value variation. Align them to the campus EN grid as
an author choice. No invented stains, damage, signs or sampled imagery.

The shader only colours the intersection of paving-grey and the nine-vertex
surface 仙林/surfaces/003, from the row's apron link, not all buff ground or
a bounding rectangle. No geometry, collision, camera, light or vegetation
changed. Perspective joints now lead to the outer piers and quieten in the
distance. The ground is still quite clean; the historical view is closer,
more oblique and more occupied, not a verified frontal match.

Control: v4 post GLB and the same p3 P17 daylight context, injecting only
shop_apron_enu from the new truth extract. Both WebGL2 controls reproduce p3.
The full newly compiled terrain is **not** part of this isolated comparison.
Chrome 151.0.7922.34, SwiftShader, 480 × 270, bake on. W1 repeated identically
per backend. P4 on/off is byte-identical per backend. The preview JS grows
1,177 raw bytes, the context 421 bytes, with no additional textures or draw
calls. This is not a hardware frame-rate test.

```text
9a556b9df1167c915e2dc6137155f73cedc4240eeb8decb5117646884cb8017c  apron-off-W1-webgl2.png
d67c95fdff82eefd0439aa63a6db8b3a7f83190429c9215693df578a4777f952  apron-on-W1-webgl2.png
402001e02eb4dedaa8b998541a9852198d3ad68b397a361ec07ca127378b2d4f  apron-off-W1-webgpu.png
4a36c4260920899162ddd329028b55e04afa0b1e7e583b1a417e89a0abd126d5  apron-on-W1-webgpu.png
b104f328bbdda364814d65b76636ce0d37f4f139d6c4bcd6f18d627850f71c22  apron-on-P4-webgl2.png
33d1fef5d91ded130423f2e0b08c5a3c12a5bf8f422fe7c81cdb978e788341ca  apron-on-P4-webgpu.png
```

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

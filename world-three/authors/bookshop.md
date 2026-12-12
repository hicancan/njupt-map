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

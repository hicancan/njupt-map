# Full Xianlin canopy reconciliation

The deployed pack had 2,454 foliage anchors; the RC and post-RC map main
with the east-avenue fix had 2,210. Matching decoded NJTS foliage anchors by
XY within 2 mm, there are 244 missing and no new locations. The tolerance is
for encoding and coordinate round-trip only, not survey accuracy. Each
of the 244 has exactly one matching historical `plant()` row of type
`green`. The woodland-only condition excluded 189 on `grass` and 55 on
unclassified green parcels (`greens/025`, 教1小公园). These are previously
shipped modeled tree positions, **not** field-verified trunk locations.
No reference images were used or copied.

The 244 points all pass the current planting clearances (buildings, water,
roads, sports, paved polygons and plaza). The released compiler's exact
ground masks were exported after road/walkway ownership, paved areas and
entry transitions were resolved. Zero points intersect any of those
masks. Nearest trunk-center distances are 0.817 m to the compiled road
fabric, 2.088 m to its separate paving partition and 165.183 m to an
authored entry-transition cut. Authored stairs in the road fabric are
covered by the road mask. No tree was reasonably removed for a new road,
paving or stair footprint. These are coordinate and representation checks,
not field clearance measurements.

The 244 anchors are restored in `twin/landscape/trees.geojson`; the existing
252 east-avenue rows are untouched. Ground cover, path geometry, renderer
and streaming are unchanged. The change does not widen planting rules or
seed additional points. Replace modeled positions with verified field
points when available; never infer tree removal from a ground material tag.

## Breakdown

All rows below are excluded by the same `greens.tree_covers: ["woodland"]`
rule introduced by `81532fc` together with compiler gate `fbc0f8a`.
IDs are `仙林/greens/<number>`. Chunks are the original shipped pack chunks.
The [244-row CSV](tree-canopy-audit.csv) lists each coordinate, chunk, green
ID, cover class, exclusion reason, and measured mask clearances.

| Greens ID | Ground cover | Missing and restored | Shipped chunks × count |
|---|---|---:|---|
| 017 | grass | 2 | `-1_-3` ×2 |
| 020 | grass | 6 | `0_-7` ×6 |
| 021 | grass | 2 | `0_-7` ×2 |
| 022 | grass | 3 | `0_-7` ×3 |
| 023 | grass | 4 | `-2_-7` ×4 |
| 024 | grass | 37 | `-1_-7` ×29, `0_-7` ×8 |
| 025 | unknown | 55 | `-1_-6` ×30, `-1_-7` ×3, `-2_-6` ×21, `-2_-7` ×1 |
| 026 | grass | 7 | `-1_-6` ×7 |
| 027 | grass | 11 | `-1_-6` ×5, `-1_-7` ×1, `0_-6` ×5 |
| 028 | grass | 8 | `1_-6` ×3, `1_-7` ×5 |
| 036 | grass | 1 | `-2_-6` ×1 |
| 037 | grass | 1 | `-2_-6` ×1 |
| 038 | grass | 1 | `-1_-6` ×1 |
| 039 | grass | 2 | `-1_-6` ×2 |
| 040 | grass | 2 | `-1_-6` ×2 |
| 041 | grass | 1 | `-1_-5` ×1 |
| 042 | grass | 1 | `-1_-5` ×1 |
| 044 | grass | 2 | `-1_-6` ×2 |
| 045 | grass | 1 | `-1_-6` ×1 |
| 046 | grass | 1 | `0_-6` ×1 |
| 047 | grass | 1 | `0_-6` ×1 |
| 048 | grass | 4 | `-1_-6` ×4 |
| 049 | grass | 1 | `-1_-6` ×1 |
| 050 | grass | 2 | `-2_-6` ×2 |
| 051 | grass | 9 | `-1_-5` ×5, `-2_-5` ×4 |
| 052 | grass | 1 | `-1_-5` ×1 |
| 053 | grass | 1 | `-1_-5` ×1 |
| 055 | grass | 3 | `0_-5` ×3 |
| 056 | grass | 2 | `-2_-5` ×2 |
| 057 | grass | 7 | `-1_-5` ×4, `-2_-5` ×3 |
| 058 | grass | 2 | `0_-5` ×2 |
| 059 | grass | 4 | `-1_-5` ×4 |
| 060 | grass | 2 | `-1_-4` ×2 |
| 061 | grass | 1 | `-1_-4` ×1 |
| 062 | grass | 3 | `-2_-4` ×3 |
| 063 | grass | 3 | `-2_-4` ×3 |
| 064 | grass | 1 | `0_-4` ×1 |
| 065 | grass | 2 | `-1_-4` ×2 |
| 066 | grass | 1 | `-1_-4` ×1 |
| 068 | grass | 14 | `-1_-4` ×11, `-2_-4` ×3 |
| 069 | grass | 9 | `-1_-3` ×7, `-2_-3` ×2 |
| 071 | grass | 1 | `-2_-4` ×1 |
| 072 | grass | 1 | `-2_-4` ×1 |
| 073 | grass | 1 | `-1_-4` ×1 |
| 074 | grass | 1 | `-1_-4` ×1 |
| 075 | grass | 1 | `-1_-4` ×1 |
| 076 | grass | 1 | `-1_-4` ×1 |
| 077 | grass | 1 | `-1_-4` ×1 |
| 078 | grass | 1 | `0_-4` ×1 |
| 079 | grass | 1 | `0_-4` ×1 |
| 085 | grass | 5 | `1_-3` ×2, `1_-4` ×3 |
| 086 | grass | 1 | `1_-4` ×1 |
| 087 | grass | 2 | `1_-4` ×1, `1_-5` ×1 |
| 142 | grass | 1 | `0_-4` ×1 |
| 143 | grass | 3 | `0_-6` ×3 |
| 144 | grass | 2 | `0_-5` ×2 |

## Reproduce

- **Deployed:** map-v1.0.0 pack SHA-256
  `e62465c133c6b8923969c578924af8682354a71124f970f549cdaecafbedf3bf`.
  Retrieve the immutable [pack](https://github.com/hicancan/njupt-map/releases/download/map-v1.0.0/twin.pack)
  and [manifest](https://github.com/hicancan/njupt-map/releases/download/map-v1.0.0/twin-manifest.json)
  as `LIVE/twin.pack` and `LIVE/manifest.json`.
- **Baseline:** njupt-map `873233e621d1df61cf077bd27ce988b9de5924c1`
  (as `MAP_BASE`) and released Twinview v0.2.0 `915fd70e716058056429dd7348426282936a44ab`.
- **Legacy source positions:** njupt-map `8b750586f836b19cb1b693770b3b9b294c3e9f6c`
  (as `MAP_LEGACY`) and Twinview `26cc913756a8403de5d73d379416b2372636c76e`.

Run in the fixed map checkout, using its Python 3.12 dependency environment.
`TV_RELEASE` and `TV_LEGACY` are the two Twinview checkouts above. All
output arguments below are separate scratch paths.

```sh
CHECK=bindings/land-cover/tree_canopy_audit.py
PYTHONPATH="$TV_RELEASE/compile/src" python "$CHECK" capture \
  --map "$MAP_BASE" --masks "$SCRATCH/masks.json" --out "$SCRATCH/base"
PYTHONPATH="$TV_LEGACY/compile/src" python "$CHECK" reconcile \
  --map "$MAP_BASE" --legacy-map "$MAP_LEGACY" --live "$LIVE" \
  --baseline "$SCRATCH/base" --masks "$SCRATCH/masks.json" \
  --csv "$SCRATCH/tree-canopy-audit.csv" --trees "$SCRATCH/trees.geojson"
cmp "$SCRATCH/tree-canopy-audit.csv" bindings/land-cover/tree-canopy-audit.csv
cmp "$SCRATCH/trees.geojson" twin/landscape/trees.geojson
PYTHONPATH="$TV_RELEASE/compile/src" python -m src.twin --out "$SCRATCH/fixed"
PYTHONPATH="$TV_RELEASE/compile/src" python "$CHECK" verify \
  --live "$LIVE" --baseline "$SCRATCH/base" --fixed "$SCRATCH/fixed" \
  --trees twin/landscape/trees.geojson
```

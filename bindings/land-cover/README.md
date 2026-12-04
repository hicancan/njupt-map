# Ground cover, planting and water evidence

The authored polygon is the single horizontal outline, including its holes.
The optional green `properties.cover` is `grass`, `meadow`, `scrub` or
`woodland`. On water it is `pond`, `basin`, `lake` or generic `water`.
An absent value is unknown: a park is land use, not proof of grass or trees.
Each water polygon points by ID to one existing terrain water-level control.
The classification does not add levels, retaining walls, colours or textures.
No reference imagery is redistributed.

## Reconstructing cover

Inputs are two archived OSM extracts and [six narrowly scoped OSM
ways](../../observations/providers/osm/仙林/regional-cover-20261204.geojson)
used to cross-check overlapping water and the full park extent. The latter
contains geometry, geographical tags, OSM ID/version, retrieval URL and
response SHA-256. © [OpenStreetMap
contributors](https://www.openstreetmap.org/copyright), [ODbL
1.0](https://opendatacommons.org/licenses/odbl/1-0/); preserve attribution.
See [per-match sources, hashes, versions and residuals](osm-matches.json).
The build neither needs a live service nor reads source imagery.

`derive.py` reconstructs closed ways and complete multipolygons (including
embedded Overpass way geometry; holes subtracted). EPSG:32650, IoU ≥ 0.99
and symmetric boundary Hausdorff ≤ 0.15 m. Conflicting physical labels or
ambiguous matches are rejected. This is **agreement with a shared source**,
not independent survey accuracy. `--write` refreshes properties and bindings,
never authored coordinates. A later resurvey should explicitly revisit
the footprint-hash fixture.

| Layer | Source-attributed | No physical class | Min IoU | Max boundary difference |
|---|---:|---:|---:|---:|
| Green | 228/272: 200 grass, 12 meadow, 11 woodland, 5 scrub | 44 | 0.999222 | 0.107 m |
| Water | 14/29: 6 pond, 4 generic water, 3 lake, 1 basin | 15 | 0.996555 | 0.095 m |

All 301 geometries/holes and identifiers are unchanged. The unclassified
footprints are still present. The site's existing background/material is
unchanged; it is not evidence that all unclassified land is a maintained lawn.
See also the [physical datum and optical shore comparisons](../terrain/README.md).

## Regional coverage and overlapping water levels

[Reproducible comparison](regional_check.py);
[source and compiler-contour measurements](validation/regional-evidence.json).
Measurements below are **original author polygons** in local projected metres.
The current OSM ways independently retrieved from the service still overlap
at these locations; changing to the latest outline does not resolve which
level applies. The levels are authored EGM2008 metres, not a new gauge survey.

| Water IDs | Levels (m) | Area of overlap | Candidate treatment |
|---|---:|---:|---|
| 006 / 029 | 7.0 / 9.5 | 7,091.10 m² | Unknown wet |
| 008 / 029 | 10.5 / 9.5 | 72.49 m² | Unknown wet |
| 010 / 028 | 11.5 / 11.5 | 52.46 m² | Single level; dissolve |

In the twinview regional partition, unknown wet means **no dry support and
no horizontal water face**. There is a visible hole, not a silently assumed
water level. Keep both original boundaries and controls. The uncertain area
is 7,163.60 m² in the raw outlines and 7,165.63 m² after the existing compiler
contour simplification. The regional integration must subtract *all* wet
areas from terrain fill, not just the five bodies in the old campus clip.
Region-wide packed geometry and navigation must be verified after integration;
a partition test alone is not proof of either.

The full Yangshan Park OSM outline (way 1390010005) extends 53.28 m farther
east than the clipped author membership polygon; 14,849.33 m² of the source
park is outside that polygon. Use the **full** OSM perimeter and the mapped
Ding Hill footprint when testing actual terrain triangle coverage, not a grid
metadata bounding box. This does not justify treating the entire park as grass.

## Visible change and runtime cost

The old rule seeded random groves on any mapped sufficiently large green.
`greens.tree_covers` now restricts these unsupported plantings to explicitly
eligible cover. Independent authored woods, roads, banks and courtyard
plantings are retained, including where they coincide with a lawn.

| Same site, seed and frozen inputs | Before | After |
|---|---:|---:|
| Generic grove trees on explicit grass / unknown / woodland | 189 / 307 / 29 | 0 / 0 / 29 |
| Road / shore trees | 174 / 86 | 174 / 86 |
| Authored woodland / courtyard / residence | 1,190 / 23 / 411 | 1,190 / 23 / 411 |
| Forecourt / total trees | 44 / 2,453 | 44 / 1,957 |
| Manifest / full pack (bytes) | 145,591 / 4,109,054 | 145,408 / 4,100,831 |
| Eager compressed / palette compressed (bytes) | 377,199 / 120,100 | 377,199 / 120,100 |

These are modeled instances, not a tree census. Five non-grove groups (road,
shore, woodland, courtyard, residence) have byte-identical coordinates and
placement parameters. In forecourts 30 of 44 coordinates stay fixed; 14
change when spacing no longer competes with the old groves. All 44 stay in
the authored planting beds; max distance to the nearest former tree is
15.885 m, not an inferred displacement of a particular physical tree.
[Production planting audit](validation/grove-audit.json).

[Four same-camera native screenshots](validation/same-camera.webp);
[per-frame evidence](validation/screens.json); [costs and fixed-pose
geometry](validation/cost.json). Gate, avenue, library and ridge are
960×540, noon at UTC+08, normal grade. Each fixed pose loads fewer bytes
(8,215 / 4,182 / 906 / 8,406 fewer respectively), triangles and draw calls.
The baseline is the unmodified pre-wave site/compiler, not a comparison with
the other branches integrated. Candidate and baseline screenshot source PNG
digests and camera-file digests are recorded.

A 30-second time-driven native orbit under the same software Vulkan renderer
(llvmpipe LLVM 19.1.7, two software render threads) measured mean/P95 frame
time 582.27/814.25 → 494.61/696.20 ms. **Peak process RSS increased**
976,672 → 1,000,580 KiB (+2.45%). Time-driven orbit reads were 3,615,931 →
3,617,836 bytes (+1,905); 191 → 190 chunks, not identical poses. Unlike
the fixed-camera comparisons, this is one run per revision, not statistical
proof or an actual GPU/phone budget. No release-performance gate is claimed.

The [packed near-water check](validation/water-audit.json) reads the five
bodies actually drawn in the old campus+250 m clip; min outline IoU 0.990476,
max per-vertex level error 2.119 mm, no dry faces inside the 2 cm-safe
wet region. One is a partially visible outer waterway (015). These are
not 29-body or full-region acceptance results.

## Replay

Install the paired candidate `twinview/compile` (including regional_water)
and the repository's ordinary Python dependencies. From the repository root:

```sh
python bindings/land-cover/derive.py
python bindings/land-cover/regional_check.py
python bindings/land-cover/planting_gate.py
python -m pytest -q tests/test_ground_covers.py tests/test_twin_terrain.py
python -m src.twin --out build/twin
python bindings/land-cover/water_gate.py build/twin
```

For the four screenshots, use the frozen camera JSONs in the independent
axis review and the native renderer. Run `screens.py BEFORE_PNG_DIRECTORY
AFTER_PNG_DIRECTORY CAMERA_DIRECTORY OUTPUT_DIRECTORY` to regenerate the
contact sheet and its hashes. Preserve original PNGs for pixel-exact checks.

## Expanded-terrain check (paired terrain candidate, not whole-wave signoff)

The [emitted-pack audit](validation/regional-wet-pack.json) includes all 29
registered water bodies in the expanded regional candidate, not merely the
near five. At each level it compares actual eager triangles with the expected
wet areas; a separate measurement uses the original, unsimplified source
outlines. The two incompatible intersections remain explicitly without
support and without any water face.

- Each body's correct-level coverage is at least **99.9536%** of the known
  physical footprint; at least **99.1385%** if compared with the unmodified
  original author polygons. At every water vertex the maximum encoded Z
  error was **8.002 mm**. All 115 formerly visible near-water triangles are
  individually unchanged (vertices compared to 1 μm).
- All 2,455 shore samples found a dry face. For the 24 additional water
  bodies, the 2,204 sampled dry-bank points are within **8.01 mm** of the
  existing water level plus its specified reveal. Sample at the middle of
  each ≤12 m segment, 0.2 m landward, including the shores of islands; skip
  wet/wet seams. In the original five, the visible authored granite trim at
  001 and 003 remains up to 0.1813 and 0.2400 m above the corresponding
  underlying grade, respectively, unchanged from the old result. Do not claim
  every visible near-bank material is a bare, at-level earth bank.
- A 5 cm boundary band is excluded from the *interior overlap* check only:
  zero land inside the resulting wet interior; zero water/land inside the
  unresolved interior; zero cross-level double cover there. The band is not
  the source-geometry accuracy. Total duplicate XY of the water triangles
  including quantized edges is 0.06034 m².
- The [native walking control](validation/regional-walk.json) loaded all fine
  chunks and paired release artifacts into the actual walking controller.
  At the maximum-inscribed-circle centres of the two incompatible zones the
  old, unmasked regional terrain incorrectly allowed a short walk; the
  masked regional candidate returns `no_standable_start` at both. Both
  nearby dry controls still reach the end of their short segment. This is a
  focused non-support check, not a claim of a full campus walkthrough.

There are two important negative controls. Rendering a level-water polygon
without subtracting it from the regional dry fill gives a visible lake but
lets the character walk through it. Taking a Boolean `wet_union - level`
to find the other lakes can leave nearly zero-area residuals along the
same lake's own edge: buffering those residuals can wrongly suppress a real
dry-bank constraint. Derive other levels from their explicit positive
geometries. Before the latter fix these tests exposed genuine regional dry
bank differences, up to +6.902 / −4.938 m before shoreline tying; they
are not evidence for changing the original water elevations.

Replay on expanded terrain:

```sh
python bindings/land-cover/regional_pack_gate.py REGIONAL_PACK --near-baseline NEAR_PACK
python bindings/land-cover/regional_walk_gate.py NATIVE_WALK_DRIVER PAIRED_RELEASE_DIR REGIONAL_PACK --unmasked-control UNMASKED_REGIONAL_PACK
```

The native driver is the independent terrain review's `walk-replay.rs` in
`--line` mode. The receipt records binary, normalized artifact and pack
digests. Remove the optional negative control if it is not being assessed.
The four pictured camera views above still apply only to the isolated
planting change; the combined candidate must use its own native screenshots,
costs and independently signed QA.

The near test retains *two different* numbers when combining other terrain
branches: triangle identity and the actual horizontal/vertical delta for each
water body. A dry-ground packing lattice can change vertex integers even if
the five authored shapes and levels remain untouched; never infer
byte-identical faces from a good outline check. The physical check measures
the surfaces actually visible inside the same old campus clip, including any
sub-centimetre differences at the clipping edge of partially visible water
015. It also reports exact-vertex identity separately, without weakening
the formerly measured result for the **isolated** regional pair above.

When the road/paving compiler branches are present, replay the cross-lane
mask check using the exact source checkout and compiler that made the pack:

```sh
python bindings/land-cover/hardscape_mask_gate.py FULL_COMBINED_PACK --site FULL_COMBINED_SITE
```

This captures the real road and paving layout after entry cuts. It reads the
*emitted* grass and water triangles and reports both full raw XY intersections
(including encoded edge differences) and intersections >5 cm inside the
planned hardscape. The raw author-green/road overlap is also reported:
a road crossing a mapped green area does not entitle two rendered surfaces
to occupy that same space. It does not infer a sidewalk from a grass tag.

### Authoritative walking versus visible terrain

A pack declaring `ground_support.format = heightfield-walk/1` encodes
non-rendered support instances using mask 4. The visual audits above **skip**
those instances. `physical_wet_gate.py` does the converse: it decodes only
the flagged support, measures its overlap with the known and unresolved wet
interiors, and runs the actual native controller with all detail loaded.
Its 33 fixtures comprise a maximum-inscribed-circle centre for each of the
29 registered known wet regions, both unresolved intersections, and the two
local dry controls. A reference-only visual pack at a legitimate dry point
must be refused for lack of authoritative support. Do not substitute old
walking binaries or material-based classifications.

```sh
python bindings/land-cover/physical_wet_gate.py REBUILT_DRIVER PAIRED_SITE PHYSICAL_PACK --driver-commit FULL_NATIVE_REV --visual-only-control VISUAL_ONLY_PACK
```

Projection into wet XY is deliberately **not** enough to classify a surface:
`validation/first-physical-wet.json` retains the raw projected positive area,
its underwater ID, actual encoded Z, and the full native bridge crossing.
The generic audit independently sweeps the mapped bridge alignment by its
registered deck width and permits a physical overlap only for that named
water, above at least the full slab thickness. It rejects any unsupported
lateral spill beyond the actual half-diagonal of one encoded XY position,
additional stacked surfaces, submerged decks, and all support on unresolved
water. It does not discard a crossing simply because its endpoints are dry.
Unexpected wet-centre stands are never moved, and no water level is changed.

In the **first integrated physical candidate** (not final platform signoff),
all 31 wet starts were refused and both dry checks arrived. The actual
registered lake crossing added a further 63.375 m native walk to the other
abutment. Its 354.066 m² projection onto water 001 is 0.531–1.219 m above
that water, not flat land; after the encoded half-step bound (5.524 mm) no
support protrudes beyond the registered deck. The unbuffered footprint
comparison, 0.131 m² difference on the outer side, is retained explicitly.
No known-water centre, unconfirmed overlap, or other lake gains walkability.
The full-package pack, runtime and normalized file digests are in the receipt.
All 861 encoded visual water faces in the frozen V7 pack had identical decoded world-triangle positions to 1 µm across packages
(not a claim about compressed bytes).

A visual shoreline can be generalized while a raw author ring contains an
indentation. The walking test now also repeats the entire spatial audit on
**all original author rings, including holes**, as well as the generalized
mesh contours. End-to-end booleans in the *first* diagnostic receipt above
cover the generalized masks and native points only: with the original rings,
an earlier package (`b07ecb85…`) had 122.3622212 m² of unregistered support
inside the same 5 cm inset, even though the 31 wet starts were all refused.
This is why a few negative sample points cannot substitute for a whole-shape
spatial audit. `validation/actual-physical-wet.json` records the post-fix
native run and both spatial checks: 0 m² unregistered support, both unresolved
interiors unsupported, the registered deck still traversable, and the visual
water positions preserved. Compare original/derived visual boundaries without
turning a visualization gap into a route or changing a lake elevation.

## East teaching avenue canopy continuity

The rendering regression east of the teaching buildings was caused by the
interaction of this branch's woodland-only procedural policy (`81532fc`)
and the compiler gate (`fbc0f8a`). The existing east garden parcel
`仙林/greens/016` has no explicit physical cover class. The previously
released payload had 339 foliage anchors there; the original RC had 87
before the renderer read a single byte. A park/surface polygon's use or
missing land-cover tag is not an assertion that it contains no trees.

The correction keeps 252 previously shipped anchors in the independent
`twin/landscape/trees.geojson` layer. It neither edits the parcel nor
reenables generic planting on arbitrary grass. The procedural grove in
the previous release is a modeled authoring reference, **not** a survey of
individual trees/species. The restored positions and proxy species come
from the pinned shipped layout and are verified against its actual encoded
foliage instances. A verified point inventory can supersede this continuity
fallback without reclassifying the ground. No public or private image pixels
are used, and these tree IDs are independent of any provider or ground tag.

To reproduce, use map `8b750586f836b19cb1b693770b3b9b294c3e9f6c` with
Twinview `26cc913756a8403de5d73d379416b2372636c76e`'s `compile/src` on
`PYTHONPATH`. Download the [immutable published pack](https://github.com/hicancan/njupt-map/releases/download/map-v1.0.0/twin.pack)
and [its manifest](https://github.com/hicancan/njupt-map/releases/download/map-v1.0.0/twin-manifest.json)
as `DEPLOYED/twin.pack` and `DEPLOYED/manifest.json`. Run
`python bindings/land-cover/restore_east_avenue.py --legacy-map LEGACY_MAP --deployed DEPLOYED`
and compare stdout byte-for-byte to `twin/landscape/trees.geojson`.
The candidate needs neither the old pack nor this script at build or runtime.

The remaining campus-wide diff is reconciled in the
[full canopy audit](tree-canopy-audit.md), separate from the east-avenue fix.

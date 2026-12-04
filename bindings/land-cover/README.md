# Ground-cover and water evidence

The authored footprint remains the only horizontal geometry. The optional
`properties.cover` on **greens** is `grass`, `meadow`, `scrub` or
`woodland`; on **waters** it is `pond`, `basin`, `lake` or the less
specific `water`. Missing means unknown, not lawn or woodland. A named
park is land use, not proof of a physical cover. Each water polygon still
points by ID to exactly one existing terrain control (water level and bank
reveal); a descriptive class neither sets a new water elevation nor implies a
masonry bank. No profile-specific exceptions or new colors or textures.

## Comparison with the sources

The input is the two archived OSM extracts already in this checkout, not a new
source of truth or a live build dependency. © [OpenStreetMap
contributors](https://www.openstreetmap.org/copyright), [ODbL
1.0](https://opendatacommons.org/licenses/odbl/1-0/); preserve attribution
in produced works. [Exact input digests and per-match source, version and
geometry comparisons](osm-matches.json). No reference imagery is distributed.

`python bindings/land-cover/derive.py` reconstructs closed ways and complete
multipolygon relations (all members present; holes subtracted). Both rings are
compared in EPSG:32650; accept IoU ≥ 0.99 and symmetric boundary Hausdorff
≤ 0.15 m. Conflicting physical labels or ambiguous geometry are not accepted.
This is a **source-geometry agreement test**, not a claim of survey accuracy.
The native source may be stale and does not independently measure the map.
`--write` refreshes classifications and the separate bindings, never the
coordinates. Runtime consumers do not load these bindings or observations.

| Layer | Classified | Smallest IoU | Largest boundary displacement |
|---|---:|---:|---:|
| Green | 219/272 (195 grass, 12 meadow, 7 woodland, 5 scrub) | 0.999222 | 0.103 m |
| Water | 8/29 (5 pond, 1 water, 1 basin, 1 lake) | 0.996555 | 0.095 m |

The other 53 green and 21 water footprints remain mapped; only their
classification is unresolved. All 301 boundaries, holes and feature IDs are
unchanged. Do not treat absence of a classification as absence of a feature.
No water, road or building was horizontally moved. For independent optical
shore checks and the physical datum see [terrain validation](../terrain/README.md).

## What changes in the twin

The old planting recipe seeded tree groves inside every mapped green in its
bounds, including explicit grass. `greens.tree_covers` now limits these
**unobserved generic clusters** to an explicitly eligible cover. An independently
authored tree/woodland, roadside row, bank row or courtyard can still exist on
grass; the rule is not a blanket exclusion. A missing material observation is
not used to invent a boundary color.

| Candidate vs old canopy recipe (same site/seed, frozen input) | Before | After |
|---|---:|---:|
| Generic grove trees on mapped grass | 189 | 0 |
| Generic grove trees on unclassified green | 307 | 0 |
| Generic grove trees on verified woodland | 29 | 29 |
| Road / shore trees | 174 / 86 | 174 / 86 |
| Authored woodland / forecourt / courtyard / residence instances | 1190 / 44 / 23 / 411 | 1190 / 44 / 23 / 411 |
| Total trees | 2,453 | 1,957 |
| Eager compressed bytes / palette compressed bytes | 377,199 / 120,100 | 377,199 / 120,100 |
| Manifest bytes / full pack bytes | 145,591 / 4,109,054 | 145,408 / 4,100,831 |

These are synthesized instance counts, not a campus tree census. The byte
comparison is for the full site pack, compiled against the same code and
inputs except for the planting rule and classifications (compiler baseline
`c86ca37`). Other lanes' integrated pack sizes may differ. The new recipe
needs the twinview planting compiler change on `twin-axis-green`; the site's
general dependency pin is coordinated separately.

Reproduce from this branch, with candidate twinview/compile installed:
`python bindings/land-cover/derive.py`,
`python bindings/land-cover/planting_gate.py`,
`python -m pytest -q tests/test_ground_covers.py tests/test_twin_terrain.py`,
`python -m src.twin --out build/twin`. See independent axis review for
frozen-camera runtime frames and performance before accepting the final wave.

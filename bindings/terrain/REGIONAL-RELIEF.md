# Rebuild the visible regional relief

The campus' previous height controls are calibrated local **grade**, not evidence that every field inside their rectangular bounds is a flat triangle. Preserve the campus, building footprints, calibrated approaches and prepared lake-bank collars, plus the intersected 32 m grid cells. Join the original faces there exactly; switch the unbuilt surrounding terrain to the source DSM over one more source-grid cell. On the inner hills the resulting RMS is compared to the original native raster rather than a resampled copy.

## Sources, frame and extent

* Use the four unaltered GLO-30 COGs listed by public HTTPS URL, byte length and SHA-256 in [region-sources.json](region-sources.json). The approximately 30 m, one-arc-second, pixel-is-point product supplies **surface height**, including vegetation/buildings; it is not a measured bare-earth model. Pixel-centre bilinear interpolation crosses native file edges before quantization. Horizontal EPSG:4326 → UTM 50N EPSG:32650; vertical EPSG:3855/EGM2008. Retain the scene origin (681692.108 E,3554893.117 N); local height zero = 33.5 m EGM2008. See [Copernicus licence, required credit and disclaimer](README.md#来源声明) and [official collection](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM).
* The west 丁山 and east 羊山公园 are complete OSM feature boundaries (relation/3694559 and way/1390010005 respectively); the campus 鼎山 is **another** feature (way/224938414). The three complete rings are rebuilt from pinned raw OSM snapshots, never from a partial way. These are mapped woods/parks, not surveyed geological divides. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. Recompute from observations/spatial/ using the OSM filenames/SHA-256s recorded in the author descriptor. No photographs or private maps are shipped as textures.
* Camera envelope uses the current native walking default: 1.60 m eye height, 75° vertical FOV; test aspect ratios up to 21:9, including 16:9 and portrait. A 6000 m **axial** far plane has an enclosing corner radius of 13,137.7 m at that maximum aspect. This is **not** a fixed-radius or square output, an assertion about all camera settings, or a meteorological horizon.
* Every 64 m cell intersecting the *actual* campus polygon contributes a viewshed. Raise the synthetic observer at its centre to the maximum of the surrounding nine 32 m DSM samples plus eye height; this is intentionally conservative for sub-cell changes in grade (spatial offset ≤45.26 m). From 334 observers, [GDAL 3.10.3 ViewshedGenerate](https://gdal.org/en/stable/programs/gdal_viewshed.html) GVM_Edge produced 32,484 distinct, visible zero-height DSM points in a projected, flat local scene. For 180 azimuth sectors use the envelope of the farthest visible point and both neighbouring sectors. Include the backslope/interior radially, one outward 256 m tile plus a tile half diagonal, all recorded OSM target polygons and the working-domain seed. Validation rejects a mask that omits **any** observed sample or any of the three complete OSM features.
* Result: 4,352 spatial tiles (285.21267 km²), not the enclosing 583.53254 km² rectangle. The author height grid is 673 × 849 signed little-endian decimetres, south-to-north rows; `tile_rows` records actual included tile ranges as [north-index, first-east-index, last-east-index] inclusive. Fine inner terrain is 32 m; outside the inner envelope use 32/64/128/256 m sampling. Source resolution does *not* improve with resampling. The 334-observer model is approximate; sub-grid sightlines, tree occlusion and unsampled geological continuation cannot be certified. Neither a rectangular DEM file nor an ignored terrain face is evidence of delivered coverage.

## Reproduction

Do not build from a different or private imagery provider. In an njupt-map checkout with the matching twinview compiler on PYTHONPATH (or the accepted pinned dependency):

```sh
# Download public geographic source data only. The following two programs
# require Python 3.11+, the project dependencies, Pillow and NumPy.
mkdir -p build/region-sources
python - <<'PY'
from pathlib import Path
from urllib.request import urlretrieve
import json
d=Path('build/region-sources')
for item in json.loads(Path('bindings/terrain/region-sources.json').read_bytes())['sources']:
    urlretrieve(item['url'],d/item['file'])
PY
python bindings/terrain/derive_region.py build/region-sources \
  --gdal-python /usr/bin/python3 --write map/terrain-region
# The --gdal-python interpreter needs osgeo.gdal 3.10.3 + numpy.
git diff --exit-code -- map/terrain-region
python -m src.twin --out build/twin
python bindings/terrain/audit_region.py build/region-sources > build/region-agreement.json
python -m pytest -q tests/test_regional_heightfield.py
```

Independently audit the *decompressed shipped triangles*, not the grid bounds or permissive sample tests. Record water separately from land; quantify unrepresented/unknown wet overlaps instead of counting them as rendered. Distinguish grade/DSM sample fidelity from absolute survey error, and software Vulkan from target-device frame rates. The four accepted frozen camera files are copied exactly into [region-evidence/cameras](region-evidence/cameras) for reproducibility. With the matching native renderer, use `render --data build/twin --time 2026-06-21T12:00:00+08:00 --grade normal --camera <camera.json> --out <name>.png`; the separate `--bench --width 960 --height 540` mode runs the fixed 30-second orbit.

This revision encodes regional terrain in the mandatory eager segment so the renderer and walking support see the same quantitative mesh. Spatial LoD is **not** camera-streamed LoD. The extra eager payload/CPU work is a real cost, not a first-frame performance win. Do not silently place outlying terrain in ordinary detail chunks that the ground/picking index cannot see. The unresolved, overlapping shoreline source data is not a licence to choose one of two water heights.

## Reproduced result, not a deployment gate

See [source and core samples](region-evidence/source-agreement.json), [actual same-scene eager marginal cost](region-evidence/eager-cost.json), and [raw measurements, checksums and renderer](region-evidence/render-and-bytes.json). Frozen comparison cameras are checked in under [region-evidence](region-evidence). The eight original before/after **rendered scene** screenshots are delivered as separate evidence rather than production map data; the JSON records every native PNG hash. Regeneration uses no private photographs. `python bindings/terrain/audit_eager.py` builds and recompresses the identical actual eager section, then repeats with regional inner and outer groups withheld for byte attribution. No hypothetical build is served to users.

| Same real scene | Eager wire bytes | Triangles in eager |
|---|---:|---:|
| Current geometry but with regional fill omitted (diagnostic; not supported) | 446,397 | 35,664 |
| Add near relief and known water | 779,814 | 71,892 |
| Add outer visibility LoD (actual delivered section) | 1,019,181 | 109,920 |

The original shipping pack was 4,109,054 bytes (377,199 eager). The full new lane pack is 4,822,970 bytes (1,019,181 eager). The new eager range adds 641,982 bytes, including +333,417 from inner fill and +239,367 from outer fill in the order above. Everything in `eager` is real first-range payload; removing the last rows without fixing native support is not an optimization.

| Cloud diagnostic, one fixed 30 s orbit | Old | New |
|---|---:|---:|
| First frame, ms | 427.77 | 653.69 |
| Mean completed frame, ms | 582.27 | 678.21 |
| P95 completed frame, ms | 814.25 | 1,095.57 |
| Peak RSS, KiB | 976,672 | 1,095,064 |

The software Vulkan comparison is a regression **in these observed runs**, not a statistical device-performance claim. No performance sign-off is implied. Later candidates should test topology-preserving index/vertex compression or source-error-bounded tessellation. Moving terrain into ordinary detail chunks without equivalent physics and picking support would change meaning.

117 building footprints (4,640 samples), 14,077 on-campus way points and 1,487 calibrated-boundary points preserve the existing grade to below one micrometre. All 29 authored water levels remain unchanged. On 13,587 exterior native-pixel checkpoints, RMS versus the **same product's native data** is 7.77 m (previous large extrapolated planes: 53.45 m). The 256 m outer level still underestimates a ridge by 66.36 m, actual XY 9050.545 E / 4480.693 S. It must not be presented as native-resolution outdoor ground everywhere.

Complete mapped OSM extents are included in the terrain *authoring* domain; rendered, walkable and hydrologically classified coverage are different things. Two crossing wet polygons publish contradictory heights; `regional_water` removes that overlap from all confirmed water and dry geometry. The earlier full-land preview therefore has better area coverage than the correct classified scene. Do not state that the latter has no gaps. The separate independent QA report records actual area, material and walking positives/negatives.

### Possible next-format optimization (not shipped)

The actual pack already welds *all* identical encoded position/normal/AO/UV tuples inside each mesh. A same-format diagnostic kept winding, triangles and all vertex data intact while changing only ordering: current Morton order 1,019,181 B, XY 1,016,072 B, YX 1,023,499 B, alternating 32 m row scan 1,003,420 B. Even the best saves only 15,761 B (1.55%). Tile-wise simplification in two early trials reduced triangles but **increased** the compressed range. None of these experiments changed the production pack.

A plausible future *single negotiated format* would encode each regular tile by a quantized common-grid origin, sample stride and delta-coded vertex elevations. The SW–NE index pattern, metre UVs and shared normal reconstruction are deterministic. Mixed-LoD seams, authored control facets/tie collars and arbitrary footprints would have explicit sparse edge splits and connectivity. The one decoder must reconstruct exactly the same canonical triangle set feeding rendering, picking, camera height and walking, including the explicit no-support wet mask. No alternate pack or two-source visual/physical ground is proposed. Use the measured current marginals as ceilings, **not** promises: even eliminating every byte attributed to the outer regular group could save at most 239,367 of the measured eager wire bytes in this ordering. Savings for the near 333,417-byte marginal depend on its nonregular geometry. Initially demand byte-identical canonical decoded geometry (zero additional metre/angle error); if a bounded approximation is later authorized, publish per-tier maximum, P95 and per-surface seam/height changes on real controls. Require decoder equivalence tests and the same three-platform camera/walking/performance checks before any pack-version change. Existing readers, type contracts and published pack format are unchanged here.

### Held-out range check

`python bindings/terrain/audit_extent.py <verified-raw-tile-directory> --gdal-python /usr/bin/python3` tests 861 previously unused on-campus observers (32 m lattice, 1.60 m eye) and each frozen camera's actual view frustum against the issued tile rows. [Results](region-evidence/observer-holdout.json): all 31,047 ground-observer-visible samples are in-domain; the three ground cameras likewise have no outside cells. The 930 m local-Z aerial camera is **not** a ground eye: 3,682 of its 37,631 DSM-visible in-frustum samples (9.78%) fall beyond the issued domain. The screenshot shows the unfilled outer boundary. This does not invalidate the walking viewshed but prevents any claim of complete high-flight coverage. A separate, size-measured aerial envelope, not fog or UI, would be required.

### Physical-page source contract

`terrain_support(terrain, area, water_surfaces, *, authored_flat=None)` in the compiler supplies the positive sparse domain, the current corrected ordinary ground facets and the forbidden wet mask. A facet carries its polygon and `(ox, oy, oz, dz/dx, dz/dy)`; compute `oz + (x-ox)*dz/dx + (y-oy)*dz/dy`. The domain is **before** water subtraction. The mask includes known near/regional water and unresolved inter-level overlaps, preserves islands, and does not estimate a water-body geometry from its registration point. No-terrain input has no implicit supporting surface; a separately supplied authored planar polygon is required. Rendering/road paint, material names and loaded chunks are not source data. Legitimate road/entry structures may separately override the ordinary grade.

For the current regional data, [142 realized source probes](region-evidence/physical-source.json) include campus control grades, all regional sampling tiers, known wet, unresolved wet and a point inside the grid rectangle but *outside* its sparse domain. Rebuild directly from the author TIN or check explicitly signed physical `0x4` instances:

```sh
python bindings/terrain/physical_source_oracle.py --write build/physical-source.json
python bindings/terrain/physical_source_oracle.py --read build/physical-source.json --pack build/twin
```

The second command must reject pre-contract/visual-only packs. It does not validate ramps, steps, bridges, indoor floors or complex multi-level operations; those require the related structural and navigation tests. The full forbidden wet area is not the area of the gap inside the east park alone.

Distribution and display have distinct checks. See the [public ground release checklist](../../docs/ground-release-notices.md) to validate the actual emitted twin manifest and enclosing release, including the licence-required modified-data credit / liability wording and the direct ODbL URL.

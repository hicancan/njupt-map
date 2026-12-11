# Registering the seven Xianlin aerial panoramas

Aerial poses are **binding estimates**; they do not modify authored coordinates, enter
the game build, or establish surveyed camera positions. Rebuild without photographs
or network access:

```sh
uv run python -m src.bindings.panorama_air
uv run python -m src.bindings.panorama_air --check
uv run python -m unittest discover -s tests -p test_panorama_air.py
```

`aerial.json.scenes[scene]`: `xy_m=[east,north]` relative to the authored
EPSG:32650 origin; `z_m` above the same vertical datum as the continuous
world terrain; `height_agl_m` subtracts the local grade; `heading_deg` is clockwise
from UTM **grid** north at pano `ath=0`. The unit vector for heading `H` and hotspot
`(a,v)` is `(sin(H+a)cos(v),cos(H+a)cos(v),-sin(v))` (angles in radians).
A pitch past 90° crosses the nadir; simply clipping it at 90° is incorrect.
`wgs84_lonlat` is derived from the fitted pose, not a datum label for the original pin.

**Pin frame.** The source owner confirmed that the tour's Baidu Maps plug-in
supplied BD-09 geotags and corrected the upstream README at `336849c`. The pinned
observation revision does not change; its earlier WGS84 description is historical,
not the datum in use. The existing fixed-pin comparison holds out an entire
building label at a time and retains the WGS84, GCJ-02 and BD-09 residuals. The
BD-09→GCJ-02→WGS84 conversion is approximate, not a survey transformation. Even converted pins are approximate: scenes with large position shifts
are explicitly reported. The pinned source-index `north_deg` values are the panorama ath of true
north. For each scene (and every held-out fold), initialise heading from the grid
bearing of a 20 m geodesic pointing true north minus this ath. It is **an initial
guess, never a heading observation or penalty**; labels and pixels may overturn it.
At Xianlin the grid bearing of true north is about −1.03°. Sign comparison is
reported after fitting, but the convention itself is declared by the source. No reliable magnetic, survey or EXIF north is claimed.

**Buildings and observations.** `aerial-controls.json` explicitly maps historical
Chinese text to authored features, and records why other labels are not usable.
An historical building label is a noisy roof proxy, not an observed roof corner.
Initialise yaw from wrapped bearings and altitude from down-angles. Fit the level
camera's E, N, Z and yaw with soft-L1 residuals around the corrected pin; nearby
large-footprint centroid proxies have reduced weight. Report all caption residuals,
including the bad ones. The per-camera leave-one-building-out errors refit without
the held label. A rerun holding that label out globally would have the same result:
each camera is solved separately. Stock global summaries are *observation* weighted,
not camera weighted. The 33 air-to-air tour links and all ground links are excluded
from the fits; the former test the poses independently of the caption selection.
Their displayed hotspot angles, too, are not survey observations.

**Real photograph refinement.** Where identifiable at full D-face resolution,
`nadir/*.json` ties specific image pixels to authored exterior-ring corners or
path junctions or lawn borders. Each records the physical target, original pixel frame, feature ID
and exact source vertex; changed vertex coordinates or roof heights require review.
Triangulated authored grade (linear interpolation with nearest fallback, before
game voxelisation) supplies target height, plus the authored nominal height for
roof picks. Digitised corners may lie on parapets or a simplified footprint.
Each feature must be predictable from other features: in each fold *all* picks on
one building/way are withheld. A photo fit replaces the label-based pose only
when held median horizontal miss improves over its label-only baseline and P90 <20 m.
Campus path segments can share a junction or whole plaza and are not independent
survey monuments. `caption_only_pose` keeps the original baseline. `control_fit_error_deg`
and `control_loo_error_deg` always refer to caption-only fits;
`final_pose_caption_error_deg` and `unfitted_peer_error_deg` refer to the final pose.
`loo_*_mad` describes sensitivity to one feature/label, **not** a confidence interval
for camera or ground station position. Lack of assigned roll/pitch is an assumption
of level cube orientation, not a measurement. Do not turn these uncertainties into
false centimetre or camera-location claims.

**Visual check (optional):** fetch the scenes named in `nadir/*.json` with
`uv run python -m src.acquire.panorama <scene...>`, then
`uv run python -m src.bindings.panorama_air_overlay`. Output:
`build/world/panorama-air-control.jpg`. Circles mark digitised image evidence;
crosses project final poses back into those photos (not independent validation).
The reported metre metric is *horizontal point reprojection miss at target height*,
not the error in geodetic position; angular metrics are unit-sphere great-circle
distances in degrees. A low photo reprojection error alone cannot validate a
camera position for a ground panorama connected by an imprecise hotspot.

**Independent Dingshan check:** the down face sees one small pavilion (its actual
roof has six tips; the map footprint has four corners). Do not invent a one-to-one
corner match. Instead, the front and right faces show the library and four faculty
buildings. Fourteen manually digitised library wall/grade and roof-outline pixels
are stored in `oblique/xl_air_dssd.json`; none enter the pose solver.
`uv run python -m src.bindings.panorama_air_holdout [--check]` reconstructs the
external residual, plus a *separate diagnostic* oblique-only adjustment validated
on whole unseen buildings. AGL, roll and pitch are not survey ground truth.
`--overlay build/world/panorama-air-oblique.jpg` draws those independent points and
the binding predictions on the original photos (captured with the same acquisition
command as above). The scene's F and R faces are required only for the picture.

### PANO-001: pinned source and independent resection check

The seven Xianlin stations were independently reconstructed from source revision
`85768499bc303656574d180da65413a133bb1f40`: use BD-09 → GCJ-02 → WGS84 →
local UTM 50N, project geographic north into that grid, and subtract the source's
`north` angle for initialization. The 49 building labels are fitted proxies, not
surveyed point targets. All seven stored positions and headings reproduced to
within 0.001 m and 0.001°. That is a numerical agreement check, not a position
accuracy claim.

Five stations have nadir image controls. Their 60 leave-one-feature-out point
reprojections have a horizontal median of 2.04 m and maximum of 11.26 m. Dingshan's
14 separately withheld oblique pixels have a median error of 1.80° and maximum
2.27°. The Sports Venues station (`xl_air_bmlk`) remains label-only. Across all
seven stations, 33 air-to-air navigation directions excluded from fitting differ
by a median of 5.03° and maximum of 17.80°. These arrows are not survey tie points.

Verify source registration with `python -m src.acquire.panorama_source --source
../njupt-panorama --check`. Run `python -m src.bindings.panorama_air --check` to verify the aerial data and
`python -m src.bindings.panorama_air_holdout --check` for the oblique checks.

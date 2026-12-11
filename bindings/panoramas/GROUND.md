# Quantifying a ground viewpoint, not guessing a look-at target

Rebuild in this order, without downloading the photograph JPEGs:

```
uv run python -m src.bindings.panorama_air
uv run python -m src.bindings.panorama_visual
uv run python -m src.bindings.panorama_ground
uv run --with pytest python -m pytest -q tests/test_panorama_ground.py tests/test_panorama_visual.py
```

The original photos are inspection evidence; numerical controls retain source cube-face hashes, face/pixel conventions and their fit/holdout roles. World geometry reads only authored layers. Ground estimates write only **bindings**. All coordinate estimates use the campus-local UTM 50N grid, vertical metres relative to the 33.5 m datum; grid north is not true north. The rotation matrix columns are the cube's right, down and front axes expressed in east, north and up. Integer pixel indices are centres (the first centre is 0); thumbnail coordinates use the same convention.

## Two entirely different measurements

- `ground.json` retains all 56 ground scenes, whether there are any usable rays or not. `status` refers **only** to aerial markers. Intersect each source bearing with the first crossing of the continuous campus terrain, plus an assumed 1.6 m destination eye height. Also report the displacement if the marker instead targets a foot. Pitch is downward positive. Past-nadir markers reverse their horizontal bearing; no pitch clipping. This is a view-tour **navigation icon**, not a ground control point.
- 54 downward icon observations reach 36 scenes: 21 single-source and 15 multisource, 20 scenes with no source. The source uses uppercase in one navigation target (I Love NJUPT); canonical scene IDs remain unchanged and only lookup is case-insensitive. Choose angular residuals on the unit sphere, minimizing robust chord distances. All-source fit does not itself validate anything. Hold one complete aerial camera out, refit the others, then compare to its direction and to its separate terrain intercept. Declare at most a coarse independent *position* if **all** independents agree (pairwise ≤10 m and every holdout ≤2°). Incoming markers can never observe ground yaw. With the five-view nadir refinement at 81ac06d there are zero marker-only scenes passing both checks. Across the 33 withheld observations the horizontal discrepancy is 44.58 m median / 168.92 m maximum, and the spherical discrepancy is 4.47° median / 25.64° maximum; not the actual error at every station. The aggregate excludes single-ray sites whose internal residual is necessarily zero.
- The catalogue did not record ground interlinks. The public viewer's runtime adds 3 one-way directions; all have vertical angle 22.87°, two share the exact same 0.35° bearing. There are no reciprocal observations. Record these as editorial navigation, not as surveys of a building interior. Default look-at is relative to its own panorama, not absolute heading.
- `ground-visual.json` uses actual pixels on the **ground** photo tied to independent landmarks. `pose_status` in the main index reflects this different method. Only `supported_pose` may be used as a coarse full pose for rendering; a diagnostic is retained but is not a valid match. Ground pose is not geometry/appearance acceptance.

## Current ground controls and limits

| Ground scene | Fit | Held back entirely | Outcome |
|---|---|---|---|
| 文苑路路口 | Centreline bottoms of 3 photographed flags + 2 opposite verge corners tied to south-gate nadir; two straight flagpole axes level the cube; only west verge sets height | All 4 authored gate-column bearings and 腾飞石 bearing, centre pole for vertical, east verge and stone foot for height | Full approximate pose, [59.64, −883.25, −15.58] m, front grid yaw 0.15°. 5 bearing holdouts RMS 1.87°, max 3.79°; two independent height checks differ by −0.14/+0.02 m. Local eye height ~1.00 m. Nadir has its own 8-corner independent holdout of 1.53 m RMS. |
| 南门广场 | 6 measured shaft bearings on the real structure | 2 other shaft bearings (same object) and 教1 east eave (separate object) | Planar candidate only; 3 held bearings RMS 4.85°, no reliably measured vertical pose; real gate has intermediate columns absent from the model. |
| 图书馆彩虹台阶 | Free six-axis camera on front crown and first step | Complete canopy (2 tips) and the two outboard wings on separate side faces | 0.95° fitting RMS, but 10.62° RMS on independent objects and implied eye ~16.17 m above grade. **Reject**, do not compare scenes from this camera. |

For the working full-pose designation, inspect rank, separate objects, angular RMS ≤2°/max ≤4°, held vertical direction ≤1°, two separate withheld height discrepancies ≤0.30 m, and fitted eye 0.5–2.5 m above the local grade. These are engineering screening limits, not camera survey confidence intervals or a guarantee of pixel alignment. The plumb/surface method **does not assume** the height of a flag plinth or a nominal human. Height checks share the same authored terrain datum; they cannot detect a common datum or surface-model shift. The shafts/crown/toe in these checks are model geometry, not ground survey monuments. `visual_vs_aerial_ray_m` records disagreement between the independently recovered ground pose and each aerial navigation marker.

For `xl_gro_nm`, bearing inputs are linked to separate face and scale per tie. The two opposing verge corners provide translation/heading geometry in addition to the nearly collinear mast bases. Plumb lines are measured on full-resolution front-face scanlines 500 and 1200; `surface_height_ties` use the centreline of the visible ground/curb contact rather than the top of a flag base. South-gate and library source pick notes are in `visual/`. Unknown scenes are listed explicitly; never infer an adjacent door/camera, building ID, orientation or elevation from the scene's title. Future data must re-bind controls if registered source map/terrain inputs change.

### Independent second check at the plaza

`uv run python -m src.bindings.panorama_plaza` registers five uniquely ordered coloured bollards visible in both the south-gate down-face and the plaza rear face, independently of the model's gate columns. It uses the photographed paving's vanishing direction for **heading only**; do not assume this street is perfectly level. Plumb lines on an actual roadside sign and a front pillar measure tilt, withholding the opposite sign and a different pillar. The distant flags constitute one separate group and check horizontal bearing to 0.27° RMS. Despite that, four independent model plinth feet disagree with the recovered eye elevation by 0.61–1.39 m and shaft bearings by up to 5.45°. The coarse plane is extrapolated beyond the nadir registration controls; paving level, individual plinth elevations and actual shaft geometry require new calibration. The station remains **diagnostic**, not a second passing camera. Numerical source picks and report: `studies/gate-plaza-{controls,result}.json`.

### Administrative building: eastward sector, not a measured position

Two wing roof edges on the original `xl_gro_xzl/f` intersect at (302.19,393.73) on an 800×800 face. Withhold a different pair of window/sill edges: their intersection (311.53,391.17) differs by 9.69 px. The long axes of the two actual authored wings average 89.07° from grid north; roof vs window directions imply a front-face centre around **102.75° vs 101.48°**, not exactly east. This is a facade-axis estimate, not an independently levelled three-axis attitude or camera coordinate. Recompute with `uv run python -m src.bindings.panorama_admin`; add `--check-source-jpeg observations/panoramas/xl_gro_xzl/f.jpg` to repeat all four contrast traces on the SHA-checked original JPEG.

### Additional Xianlin diagnostics

- **南大门旗杆**: the independent bearing errors are 2.97° median / 4.24°
  maximum. The largest independent elevation disagreement is 0.734 m; the
  near-zero fitting error on the foreground controls does not generalize.
- **WE LOVE NJUPT**: fitting the library and one engineering building gives a
  horizontal hypothesis roughly 69.54 m from the aerial navigation icon. The
  two withheld Teaching Building 5 directions give 1.23° / 1.55° (median/max).
  No measured camera height or full pose. The old sign in the image is not the
  later red-heart structure and was not used as a map control.
- **圆楼湖景昼夜**: do not share a pose between these two scenes. A rotation
  matching three distant silhouettes to 0.15–0.27° misses three nearby stone
  markers by 36.65–47.11°. The angle between the first two markers changes
  from 10.62° to 21.03°; even allowing ±5 preview pixels on each mark, at
  least 7.03° of the angular change remains. The observed bearings and source
  tile manifest are in `studies/round-building-day-night.json`; neither scene
  supplies a uniquely measured absolute pose.

- **南操场、主体育场**: independent bearing residuals are respectively
  1.30°/2.54° and 8.67°/9.33° (median/max). The two goal feet at 南操场
  disagree in inferred camera elevation by 1.05 m. At 主体育场 the distant
  held-out objects fail even when a close corner looks aligned. Re-run
  `python bindings/panoramas/studies/check_stadium_poses.py --root .` for
  both numerical diagnoses. Neither enters the camera reader.
- **行政楼**: a horizontal candidate derived from the north wing and the
  independent eave-axis estimate gives a 0.53° residual at the island and
  12.14° at a withheld south-wing edge. See
  `studies/admin-horizontal-holdout.json`. The north wing solve is not the
  full-station result.

- **教1西侧、教3东侧**: independent angular holdout median/max are 4.55°/8.06°
  and 2.14°/3.59° respectively. The controls determine horizontal candidates
  only. Neither resection supplies validated camera height or full orientation.
- **南门广场铺装**: five real paving strips were matched in ground and nadir
  source photos. Their along-axis grade is 2.72° (leave-one-strip-out 2.68–2.82°);
  the current authored elevation surface gives 0.32° over the same line.
  Imposing that surface causes a monotonic 0.78 m drift in inferred camera
  elevation. This is a useful terrain/registration check, not an authored
  grade change, and does not explain the separate lateral column discrepancy.
  See `studies/south-plaza-grade-diagnostic.json`.
- **东门**: opposite road-edge vanishing directions agree to 0.62°. They
  constrain an axis, while the orientation still has a 180° ambiguity.
  An independent plumb line misses by 1.62° and there is no ground position
  or camera height from the road axis. See
  `studies/east-gate-bearing-diagnostic.json`.

- **图书馆彩虹台阶，独立姿态检查**: two withheld wall-plumb residuals are
  0.013° and 0.124°; independent promenade line pairs give grid headings
  91.32° and 91.97°. With that orientation fixed, four existing building
  control groups give horizontal candidates up to 35.37 m apart. The first-step
  solution is the only one with a plausible eye height, yet independent object
  bearings miss by median 9.33° / maximum 20.28°. Keep the prior rejection.
  Reproduce with `python bindings/panoramas/studies/check_library_axes.py`.
- **南一食堂北侧路口**: the ground panorama and two aerial views agree on
  the three-way junction. Unfitted directions give 0.64°/3.26° median/max.
  The height is still assumed, and substituting a footprint vertex for a roof
  edge can miss by 18.74°. See `studies/canteen-junction-diagnostic.json`.
- **东门内侧候选**: road direction and visible sports-fence corner suggest a
  position 85.86 m from the map's East Gate point. This location has only one
  external object check and no independent height; do not substitute it for the
  gate or expose it as a complete camera (see `studies/east-gate-station-diagnostic.json`).

### 南门外: independent bollard-height check

The original basin-derived elevation failed a 0.30 m held-out check, with a residual of
0.32579 m. Do not remove that original observation. With XY, heading, and
leveling unchanged, three west-row bollard ground contacts determine the camera
elevation. Seven withheld ground contacts, including all four original height
checks, now disagree by 0.09936 m median / 0.20911 m maximum. Thirteen
withheld bearings give 1.33° median / 2.57° maximum (RMS 1.74°). The released
station is `xl_gro_nmwai`, separate from 南门广场 and from the six framed
appearance comparisons. The observation protocol and old failing result remain
in `studies/nmwai-bollard-protocol.md` and `studies/nmwai-original-result.json`.

- **旧材料楼**: the historic sign and mapped shape identify today's 教5; the
  new Materials Building is 640.51 m away by mapped footprint centroids.
  Of two road-axis hypotheses, independent eaves miss 0.88° and 48.92°.
  The day and night views are close but do not agree by one exact rotation
  (seven unseen correspondences, 0.45° median / 0.72° maximum). No pose
  transfer or sign-off. The two `check_materials_*.py` studies reproduce
  the numerical findings.
- **行政楼远景、樱花侧面**: frozen administrative XY/yaw checked against
  three distant landmarks triangulated from two aerial stations gives
  median/max 0.37°/0.53°; the previously rejected near south-wing control
  is not silently dropped. At the cherry-blossom station, one of the two
  incoming rays implies visibility through 18.84 m of building footprint,
  while the other permits visibility and has 0.64°/0.09° at the tested edges.
  These are useful locality checks, not a complete pose or an accepted view.

### Additional checks on unresolved sites

- **南门广场**: nine added near-ground contacts agree on inferred elevation
  within 0.112 m of their median, yet the four older withheld column
  contacts still disagree by 0.389–1.167 m. A separate three-station
  same-flagpole test and six additional plumb objects also reject a simple
  correction to the entire photo's pitch. The observations cannot isolate
  a physical surface change from capture or local registration error.
  See `studies/south-plaza-cross-camera.json`.
- **教1花前/门口**: road and plumb estimation gives independent
  Teaching Building 2 bearing medians/maxima of 1.41°/5.27° and 9.24°/10.65°.
  Two aerial re-intersections of the same photographed plinth corners
  differ by a median 20.42 m, max 22.30 m; neither site is signed.
  See `studies/teaching_curbs/`.
- **湖边园景与小径**: a building axis supplies a view direction near 87.04°,
  but independent aerial picks of the same corner miss by 10.27 m.
  Two visually plausible small-path junctions are 29.49 m apart.
  See `studies/garden-landmarks.json`.
- **学科楼片区**: whole-object angular holdouts for the central garden and
  computer building west are 15.02°/29.21° and 7.54°/8.89° (median/max).
  Their shared fitting building is not independence. See
  `studies/academic-garden-diagnostics.json`.
- **北区篮球群与旧体育馆**: the registered ground views and one aerial
  show the same narrow grandstand but not a reliably identifiable common
  ground contact. A 12 m canopy-height perturbation changes the predicted
  bearing by only 0.515°, below the gym candidate's 1.689° independent
  bearing RMS; it cannot determine camera elevation. See
  `studies/north_athletics/`.

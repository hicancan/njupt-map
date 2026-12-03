# Campus observation cameras

The original building benchmark uses building-form vertices; the additional cameras here can use independently identified terrain or court controls. The transform and camera JSON convention are the same. Fit quality is never a building-silhouette score.

| Area | Observed frame | Fit | Withheld check | Valid use |
|---|---|---|---|---|
| Athletics | [North pitch, BV1934y1g7zT at 201 s](BV1934y1g7zT-201.json), source 1920 × 1080 | Four mapped outer turf corners, 0.873 px RMS | Three centre/halfway landmarks and four visible penalty-area corners, 5.167 px RMS, 9.247 px worst | Ground layout and linework around the northern pitch. No off-plane height control. |

The pitch polygon measures 109.15 × 68.55 m; it describes the turf, **not** the painted goal-lines. The seven holdouts were never used for fitting. Three compare midfield features with the centre/midpoints of the mapped pitch. Four compare the painted penalty-area inner corners with a nominal 105 m marked length and 16.5 m × 40.32 m penalty areas, centred on the turf. They are independently marked image features, **not independently surveyed world positions**. Camera height depends on the assumed level turf and centred square-pixel lens. Viewing direction is disambiguated by the northeast ball courts and the southwest grandstand canopy in the wider lead-in. Do not score the same four turf corners as an independent area overlap.

Recompute a pose using `python bindings/cameras/refit.py bindings/cameras/campus/BV1934y1g7zT-201.json`. A plain numeric projection regression, including the map-corner identities, runs without decoding a video: `python -m unittest tests.test_campus_registered_cameras`. Source videos and review frames remain local.

### Library, second dining hall and three housing roofs at 52 s

In [BV1934y1g7zT at 52 s](BV1934y1g7zT-52.json), the two library ground corners, the dining building's four eave corners and three eaves behind it supply nine controls: **20.42 px RMS**. The library roof shapes are not used to estimate the pose. All twelve other marked points, including the disagreeing wing corners, are kept: **41.34 px RMS**, worst **75.07 px**. The current camera is suitable for campus-scale massing, not precise wing or entrance measurements. The frontal library shot at 36 s in BV1pRj3zAEXG and BV1S3411H7VX at 187 s gave unstable independent checks; neither is a second passed camera. Published dates do not establish present finishes.

The visible library perimeter was traced before scoring. The window clips the southern base; the two courtyards and foreground tree uncertainty are excluded. `python -m src.twin.compare bindings/cameras/campus/BV1934y1g7zT-52.json --pack-dir build/twin` measures the isolated library building. On library pack `1de32b67e75190d73d036b337e1d311520056b346eb251f63bae81a7f6255919`, the intersection is **449,995 px** and the union is **527,530 px**: **IoU 0.8530**, symmetric edge mean **28.39 px**, P95 **98.23 px**. The broad fit barely clears 0.85 and does not erase the visible staircase projection and southern wing mismatch. On the same frozen pose/region library iterations 1–5 gave 0.8467, 0.8530, 0.8530, 0.8530 and 0.8530. These are **five model builds at one view**, not five independent viewpoints.

The dining and dormitory controls are useful to position this frame in Z3/Z5; their appearance is not certified solely from the corners that fitted the camera. The dormitory buildings behind the canteen are identified by their relative plan positions, independently of the BV narration.

### Materials college and inner courtyard at 144 s

[BV1934y1g7zT at 144 s](BV1934y1g7zT-144.json) is a close oblique view of the courtyard, steps, rooftop pipes and the shape of the southeast entrance. Eight roof/ground points on four exterior corners give **10.76 px RMS**. Six points withheld from the fit (two entrance vertices and four inner-courtyard vertices) give **42.08 px RMS**, worst **77.93 px**. Project each inner-ring vertex against the correct polygon hole: ring 0 is the exterior; ring 1 is the first interior. The courtyard discrepancies are meaningful, not rejection criteria to drop a measured point.

The traced exterior, excluding the fine roof pipe/mast skyline, scores **IoU 0.9629**, mean boundary error **9.86 px** and P95 **27.20 px** on pack `1de32b67e75190d73d036b337e1d311520056b346eb251f63bae81a7f6255919`. Four external corners served the pose fit, and even the coarse model already has this outer footprint: that score does **not** certify actual interior setbacks, pipe racks or facade detail. Use the six withheld landmarks and side-by-side views when reviewing Z2 work.

### How much of the 52 s position survives removing an entire object?

Run `python bindings/cameras/campus/check_groups.py` to refit the pose **and focal length** from scratch with every point on the listed group withheld. All 21 source marks are used exactly once per trial as either a control or a check; the held points cannot constrain the lens. These three tests are on **one frame**, not extra views.

| Object left out | Other-object controls | Held marks | Held RMS / worst (px, 1920×1080) | What the image supports |
|---|---:|---:|---:|---|
| Z3 second dining hall | 17 | 4 | 46.43 / 57.41 | Independently consistent with the building's placement at block scale, not an opening-by-opening model. |
| Z5 bamboo residences 13, 14, 15 | 15 | 6 | 39.61 / 52.84 | Three rows of roof eaves behind the dining hall. No evidence of facade colour or individual window bays from this frame. |
| Z1 entire library | 10 | 11 | 204.95 / 262.59 | **Rejected**: focal estimate hits 3300 px at the search boundary. The other buildings alone do not constrain the library in the foreground. |

The previously reported Z1 silhouette check retains **two library ground points**. Its roof was not fitted, but the 0.8530 IoU must not be read as wholly independent of the building. This grouped ablation exposes the limitation without replacing its original published camera.

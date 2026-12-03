# Campus observation cameras

The original building benchmark uses building-form vertices; the additional cameras here can use independently identified terrain or court controls. The transform and camera JSON convention are the same. Fit quality is never a building-silhouette score.

| Area | Observed frame | Fit | Withheld check | Valid use |
|---|---|---|---|---|
| Athletics | [North pitch, BV1934y1g7zT at 201 s](BV1934y1g7zT-201.json), source 1920 × 1080 | Four mapped outer turf corners, 0.873 px RMS | Three centre/halfway landmarks and four visible penalty-area corners, 5.167 px RMS, 9.247 px worst | Ground layout and linework around the northern pitch. No off-plane height control. |

The pitch polygon measures 109.15 × 68.55 m; it describes the turf, **not** the painted goal-lines. The seven holdouts were never used for fitting. Three compare midfield features with the centre/midpoints of the mapped pitch. Four compare the painted penalty-area inner corners with a nominal 105 m marked length and 16.5 m × 40.32 m penalty areas, centred on the turf. They are independently marked image features, **not independently surveyed world positions**. Camera height depends on the assumed level turf and centred square-pixel lens. Viewing direction is disambiguated by the northeast ball courts and the southwest grandstand canopy in the wider lead-in. Do not score the same four turf corners as an independent area overlap.

Recompute a pose using `python bindings/cameras/refit.py bindings/cameras/campus/BV1934y1g7zT-201.json`. A plain numeric projection regression, including the map-corner identities, runs without decoding a video: `python -m unittest tests.test_campus_registered_cameras`. Source videos and review frames remain local.

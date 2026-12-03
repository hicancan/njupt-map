# Exterior references by map object

Use `references.json` to go from a canonical campus map object to a source, timeline segment and exact sampled second. A prior segment link is an index, not confirmation of a building facade. An empty list means this review found no direct video link for the object. Check the source catalog for acquisition and licensing; neither the index nor its generator ships any footage. Publication time is recorded separately from capture time.

| Area | Inspect first (video ID, seconds) | What the frames establish |
|---|---|---|
| Z1 Library | BV1pRj3zAEXG 36; BV1934y1g7zT 37; BV1aj411m7PU 99; BV1S3411H7VX 187 | Frontal facade (highest roof cropped); elevated oblique roof geometry; entrance steps partly screened by trees; steps, terraces and glazing seen together. |
| Z2 Colleges & gates | BV1934y1g7zT 150; BV1jD4y1z7Zu 2330, 2400, 2478; BV1S3411H7VX 128 | Materials building mass; north gate, computing building and humanities sign; campus piloti context (no individual building sign in frame). East-facing views do not identify the east gate itself. No independent west-gate facade in this survey. |
| Z3 Canteens & services | BV1TL4y1a7nJ 100; BV1Y2XvBpE86 2; BV1jD4y1z7Zu 1820; BV1934y1g7zT 310; BV1PqDQB2Epk 126; BV118QgBPEMk 12 | Canteen 1 is explicitly captioned in 2021; canteens 2/3 exterior; activity/theatre group; canteen/dorm relationship; canteen 4 during construction. Historic student-services hall in library does not locate a current separate building. |
| Z4 Athletics | BV1934y1g7zT 201, 252; BV1PqDQB2Epk 154; BV1wh411z7pw 22; BV1jD4y1z7Zu 2190, 2211, 2250 | Northern pitch; gym construction vs later roof; older gym: frontal facade, five rings and blue roof. Field is not the indoor gym. |
| Z5 Housing | BV1PqDQB2Epk 158; BV1S3411H7VX 80; BV1KG3v6gEUY 33; BV1934y1g7zT 316 | Ying/teacher housing group, eastern group layout, K group street exterior, northern block typology. Shared family evidence is not per-number entrance, color or date evidence. |

Match a date-sensitive appearance only with a source eligible for that time. Photos and panoramas can complement videos; `other_catalog_sources` is the unverified-in-this-pass list inherited from existing bindings and may include written descriptions and historic maps. Use footage for observation only, not textures. No raw media, pixels, camera guesses, or scores travel with this index.

Rebuild with `python src/observations/build_campus_exterior_index.py --root .`. Named sample seconds in the generator are editorial observations. Camera control-point and independent-check files belong in `bindings/cameras/` only after the checks pass.

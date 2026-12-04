# Teaching Building 3 · low-wing stair roofs

The sixth-floor school diagram shows two small, freestanding stair enclosures north of the taller occupied block. They correspond to the pair of fifth-floor stair cores under the low roof. The two larger headhouses on the taller block are separate. The diagram identifies the count and the side of the building; it is schematic, not a dimensioned elevation or an up-to-date facade photograph. The private observation receipt identifies its file and SHA-256. No source pixels are part of this asset.

The two low-roof envelopes reuse the ordinary `roof-headhouse` component. For each of the fifth-floor stair cores numbered 5 and 6, fit the minimum rotated rectangle in the map's local metric frame; use the full rectangle for the outside edge of the coping. Inset the body by 0.10 m on each side so the entire 0.10 m coping allowance sits on the supporting roof. Use 4.2 m as the **estimated** total rise: it is inherited from the prior low-wing enclosure for this building, within the 3.5–4.5 m envelope specified for this revision, and leaves 3.61 m visible above the low-wing coping. The sixth-floor diagram does not measure exterior heights. Measure offsets from the union centroid of the solid building forms, as required by the compiler.

| Low wing | Envelope (m) | Yaw (ENU) | Horizontal fit |
|---|---|---|---|
| West | 5.81 × 5.21 | 1.90° | Centred on the mapped core, within 0.01 m after rounding. |
| East | 5.87 × 5.54 | 1.90° | The roof/courtyard line cuts 15.96 m² of the mapped core. Move the enclosure along the inward normal until the whole rectangle is supported: 3.00 m east. This is a constrained placement, not metre-accurate registration. |

Both enclosures sit at 18.2 m above the building base; their estimated tops (22.4 m) remain below the taller block's roof coping (22.49 m). Recheck the east placement if a measured roof outline replaces the current forms. No courtyard or building footprint has been moved to improve a score.

The shared link is its own map object, `仙林/连廊`, with two plan polygons and a 3.8 m undercroft; it is not copied into the teaching-building grammar. The facade bay rhythm, the inferred vent count on short east-facing walls and the 06 canopy remain as before. The six exterior entrance points do not establish stair counts, widths or finished thresholds. The calibrated group shots contain two roof-corner controls of this building each; none supplies a whole-building teaching-3 silhouette or a stair-height measurement.

Reproduce the support and dimensional checks:

```sh
uv run python -m unittest discover -s tests -p 'test_axis_teach3.py' -v
uv run python -m src.twin --out /tmp/t3-pack
blender -b -t 2 --python-exit-code 1 --python src/twin/blender_preview.py -- \
  --dir /tmp/t3-pack --building 仙林/教3 --radius 110 \
  --camera bindings/cameras/BV1bN41177FV-32.json --size 960 540 --samples 15 --out /tmp/t3-calibrated.png
```

For the roof inspection view, replace the camera option with `--eye 0 76 78 --aim 0 18 6`. Keep the same options on both revisions. Both images are offline CPU renders of the packed geometry; neither measures client frame time.

# Teaching 2 · Dingxin Avenue

The three authored masses have two courtyard wings (five occupied storeys up to 18.2 m) and a higher part between them (six storeys up to 21.9 m). Their mapped caps reach 18.6 m and 22.2 m respectively. The storey intervals are 3.8, 3.6, 3.6, 3.6, 3.6 and 3.7 m. These are map dimensions, not a building survey. The separately mapped elevated **仙林/连廊** retains its own footprint and clearance: the higher part *inside* Teaching 2 is not a second copy of that skywalk.

| Feature | Source and interpretation | Representation |
|---|---|---|
| Avenue-facing east wing | BV1PqDQB2Epk, 37–42 s, identifies Teaching 2 and the east wing. Large dark windows are separated by projecting, light uprights. | East-facing long runs retain their floor-by-floor window sizes, bay spacing and pier geometry. Only their pier finish changes from the wall tile to the existing diffuse light material. This is an appearance match, not proof of concrete construction. The primary east-wing front has 14 piers; the same material family on the other two masses' east returns is an inference. Other aspects keep the original wall finish. |
| Small dark openings | The existing close reading of this sequence records a group of three by three per level on the east end wall. Which surveyed wall segment carries it is unresolved. | **Missing in the current compiled detail.** No edge meets the current short-wall rule after the long window rule runs. Do not count the dormant grammar entry as a built feature, paint holes across the long windows, or treat the holes as lights. Match one cropped *observation* to a surveyed corner on the owner's machine before placing them. |
| Flat roofs and courts | BV1PqDQB2Epk and BV1bN41177FV (37, 189, 196 s) support the eastern skylight field, projecting rooftop housings, framed equipment and deep courts. Exact dimensions and placements are estimates. | The glazing is a 3 × 5 procedural skylight array; the existing headhouses are 4.20–4.45 m. Retain both courtyard voids. The `--label-parts` diagnostic pack distinguishes west, east and raised masses; globally anchored roof accessories are not individually classified by these mass labels. |
| Doors and steps | Four authoritative entrance points; no metric threshold openings or stair counts for these four points. | Keep the existing canopy on entrance 04 and leave the others as map points. Distance to the closest shell boundary is 0.751 / 0.551 / 1.025 / 1.178 m for 01…04. These are point-to-model distances, **not** surveyed errors or proof of step-free access. |

**What the camera can check.** Ten archived poses use Teaching 2 controls (25 observations, including repeated landmarks). Reprojecting the surveyed map vertex indices at their original *flat* vertical datum yields RMS **26.676 px** and maximum **61.507 px** at 1920 × 1080. They are calibration points, not an independent holdout. None of the archived target polygons scores Teaching 2 on its own. Do not report a silhouette IoU for it. BV1934y1g7zT at 283 s is a reproducible model comparison, not an independent photo-fit result. For an isolated before/after image, preserve its lens/orientation/XY and translate camera Z by the building base extracted from the pack (−16.58149 m in this scene). This is a subject-local rebase, not a new campus camera. No private reference pixels are distributed.

**Reproduce from this checkout** (set the executable paths for your machine):

```sh
uv sync --locked
uv run python -m unittest discover -s tests -p 'test_teaching2_axis.py'
uv run python -m src.twin --out build/twin
uv run python bindings/campus-exterior/check_teaching_2.py --pack build/twin --camera-out build/twin/teach2-camera.json
blender -b -t 2 --python-exit-code 5 -P src/twin/blender_preview.py -- --dir build/twin --camera build/twin/teach2-camera.json --silhouette --samples 6 --out build/twin/teach2-283.png
```

The last command renders actual packed materials with transparent surroundings. Its alpha channel compares **model against model**, not model against a reference mask. Use the same pose, integrator and sample count for the baseline. For semantic mass isolation use a separate `uv run python -m src.twin --label-parts --out build/teach2-parts`; never substitute that debug pack's size for the production one.

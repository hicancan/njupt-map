# Sports and 鼎山: evidence before appearance

These are whitebox targets, not acceptance captures or a palette decision.

| Observation | Reliable from the source | Still open |
| --- | --- | --- |
| `xl_gro_ztyc` | The pitch corner, arms and corner flag form a recognizable foreground. The old gym silhouette is a separate check. | The independent 3D holdouts rejected the proposed camera. Do not treat its estimated orientation, eye height or silhouette correspondence as a binding. |
| `xl_gro_nzqc` | A centre circle, a halfway line and opposed goals can be whiteboxed. | The ground camera failed independent checks; one goal foot implied a 1.15 m difference from the proposed eye height. Do not conflate fields and places by translated names. |
| `xl_air_dssd` | Aerial source, externally compared via 14 picks across the library and four faculty buildings. | The supplied binding is explicitly approximate. Do not assign the six visible pavilion roof tips to the four map corners or substitute a new fit. |
| 鼎山 sunset (extra) | Separate standing view, achievable through ordinary movement to a real path. | A ridge approach that actually joins the route network has not been verified. A fly-to, the aerial pose or a guessed climb does not qualify. |

The first two camera decisions are in `stadium-pose-diagnostics.json`,
panorama-poses `da9ccb4`. The aerial reference and independent holdout are
in existing `bindings/panoramas/aerial.json` and `oblique-holdout.json`.
The reference media remain private. No extra coordinate or colour
is inferred from a photograph whose pose failed.

## Grade and reachability

In the `a88a4f7` world baseline, the southern basketball polygon (`sports/003`)
has 136 orthogonal one-metre edges with a 1 m packed jump but under 0.10 m in
the authored continuous grade. The independently named `sports/008` polygon
has 215 such edges. Treat these as priorities for a surface/grade survey,
not as proof either playing slab is supposed to follow the interpolated terrain.
North football, basketball and tennis sample footprints had none.

On campus **鼎山** (not the separate western **丁山**), the `greens/018` grid
reaches +5 m relative to the campus datum. The presently registered foothill
steps `way/0865` and `way/0876` only sample up to −14 m; they do not
establish a route from grade to the crest. An [older filming account published by
the university](https://m.njupt.edu.cn/_t44/2014/1028/c218a99307/pagem.htm)
confirms people reached the summit in 2014. The [2025 park construction
notice](https://hqc.njupt.edu.cn/2025/0421/c4999a282032/page.htm) describes
planned greenways and pavilions between two plazas; it does not establish
completed trail geometry or that the historic walk remains open.

Once there is a qualified walk, use a normal standing eye height, with an
authored ridge, pavilion or other recognizable foreground and a restrained
westward horizon. Use the existing licensed regional elevation for distant
silhouettes, coarser than the campus, and keep expensive detail near the
viewer. Capture a neutral comparison and the dusk extra separately, with the
same terrain and stand coordinates. Preserve the true ridge and foot contacts,
and record frame time and bytes without calling a cloud render a phone result.

## New indoor gym (not the outdoor stadium)

The school's [year-end account](https://news.njupt.edu.cn/2025/0110/c7866a277964/page.psp)
dates this gym's opening to June 2024. The [roof contractor](https://shhonour.cn/al-info.asp?id=39&type_id=4)
distinguishes the main and training volumes. Its first two images are
design views, not trustworthy evidence for finish colour. In the third
image a real construction aerial shows a wide and a narrower metal
roof separated by a visibly open court; it supplies a third shape
cue in the stadium-side recesses and opening. Existing paired-hall
forms in `twin/buildings/新体育馆.json` are the shared starting point.
Use the renewed street-level appearance in
[BV1PqDQB2Epk](https://www.bilibili.com/video/BV1PqDQB2Epk)
near 02:32–02:36 and the existing source review before approving the
look; the historical indoor panorama is not the new building's pose.
No source image is an in-game texture.

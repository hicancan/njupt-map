# Library west stair · historical finish only

Use the west entrance shown in the university's **2016-04-11** report
(`library-36-steps`, `observation-library-stairs-2016` in the observation
catalog; the latter's checksum starts with `9c6c6edc`). That is the publication
date, not the capture date. It is not a claim about today's artwork or a
blend with the later northern flight. The photograph is not a texture or a
build input. Only the color ordering, sweep, clouds and flock inform this
original interpretation; the palette and Bezier controls are authored.

`authors/library_risers.json` describes the unfolded, upright part of the
flight in fractions of its width and rise. Read left-to-right facing uphill,
bottom-to-top. A cubic ribbon's stations give [height, left, right]. The
ribbon contracts above the broad foot and turns right near the top. The
white silhouettes cross the blue and the ribbon. Cloud entries give
[center u, center v, span]; dove entries add rotation in degrees.

The normal context build binds the chart **after** cutting and installing
the map's existing transition. Its 36 profile edges must match 72 actual
vertical triangles outside the ground prefix. The chart is not a new
surface: no additional vertices, supports, indices, decals or light sources.
The browser makes one extra draw with a clamped sRGB canvas on a clone of
the same matte stone material. Treads, cheeks and landing keep their stone
finish. At eye level the higher treads are edge-on or hidden; don't paint
fake step lines on the mural. Handrails and canopy are out of scope.

## Calibrated A/B

The current full terrain build and the frozen p11 scene are different
fixtures. For the controlled A/B, take the exact unpainted static output of
`replay_west_stair.py` (e903db8) and its calibrated p11 runtime source with npm
dependencies, *not* the simpler standalone viewer. The script checks the
input context and rebundles the unmodified viewer against the frozen SHA-256
before it patches the two material modules in a temporary directory.

```sh
python world-three/review/replay_west_paint.py --pack "$PACK_126" \
  --stage "$UNPAINTED" --runtime "$P11_RUNTIME" --out build/world-three/paint
python -m pytest -q world-three/truth world-three/review/test_reference_camera.py
node world-three/runtime/check-forecourt.mjs build/world-three/paint
```

Two runs of the same fixture had byte-identical files. The calibrated output
adds 1,919 bytes of chart data and 2,257 bytes of browser code, uncompressed.
The 6,847 positions and 11,686 ground triangles are unchanged, as are both
GLBs. Only `truth/context.json`, its hash in `manifest.json`, and `view.js`
change. Render both the locked near and W-F profiles with the same daylight,
bake, exposure and lens; keep observations and paired captures private.

- Context SHA-256: `da6a228798a6845790cf9e89d657aaf8d5fb95e514eb28486c24a87cd49dae60`
- Viewer SHA-256: `2f9e895b75857ccafebf7d09a2e937b7e352671b63c62aaac32a56bdf664d409`

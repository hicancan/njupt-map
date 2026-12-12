# Library west stair · two side guards

The [university gallery](https://lib.njupt.edu.cn/gsfm/list.htm) oblique
and entrance views (`library-gallery-west-02`, `library-gallery-west-entry-03`)
and the [2016 report](https://www.njupt.edu.cn/2016/0411/c215a100642/page.htm)
(`library-36-steps`) show narrow metal top chords, slim posts and translucent
panels on both sides. There is no rail across the mural. The interval, gauge
and pale warm glass tint are visual estimates. The break near the planters
does not establish a new full-width landing. No photo pixels, lights or
extra walking surfaces.

* Take the upper left and right endpoints of the actual 36 risers from
  `仙林/图书馆/西入口台阶` before dropping massing forms 44/61. The extra
  `entry_lips_enu` lives only in the Blender spec. Do not reuse a stale spec.
* Mount each upright on the **outside** of the stone under a tread, starting
  at #1, repeating every third tread (1.17 m). The grip centreline is 45 mm
  outside the edge and 950 mm above the line of stair noses. Twelve tinted
  panes per side. The cap meets the forward edge of form 60 on #36; beyond
  it the two stone jambs already enclose the landing. Keep the full painted
  stair clear rather than placing feet on treads or extending through walls.
* At W-F the rails read as two fine edges. From the toe, the wings show
  through the glass. From the side, the row of shoes and the wall return
  are visible. Look separately at the clear width and the existing jambs.

## Reproduce on the calibrated west scene

Starting at the repository root, use the pinned 1.0.26 terrain pack, Linux
Blender 4.3.2 and the [prior west stage](library-west.md) at `c0a31c9`. Set
`WINGS` to that static folder and `PACK_126` to the pack. In a clean build
directory the only change to the served files is `library.glb`:

```sh
out=build/world-three/rails
python world-three/truth/compile.py --pack "$PACK_126" --out "$out/truth" --specs-only
cp -a "$WINGS" "$out/static"
python world-three/tools/export.py --author world-three/authors/library_sw.py \
  --spec "$out/truth/library-sw.json" --output "$out/static/library.glb" \
  --bake-size 512 --bake-samples 32 --bake-light world-three/tools/daylight-a4ccadf.json
python -m pytest -q world-three/truth world-three/review/test_reference_camera.py
node world-three/runtime/check-forecourt.mjs "$out/static"
```

SHA-256 of the internal spec:
`54b44f2bca9139d48d3aab7330ac1407c0f1b78ae3a56819868eed5ff4e72a4e`.
Two independent exports matched:
`b1ac45744ca0e2bdb0f991a4fdd57908d512886ddfe309c8e524e4370cd01f72`
(331,088 bytes, 15,260 triangles, 2 KTX2; +11,292 bytes and +944 triangles).
The calibrated viewer, context, [paint](west-paint.md), [canopy](west-canopy.md)
and light profile are unchanged. The additional glass material, like canopy
glass, is blended and does not receive the opaque AO texture.

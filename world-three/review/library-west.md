# West façade · library

The university's [library gallery](https://lib.njupt.edu.cn/gsfm/list.htm)
front and oblique views (observations `library-gallery-west-01` and
`library-gallery-west-02`, file digests starting 96115bbf and 92e8f787)
show two street-side wings, a higher dark ribbon on each side of the
atrium and short projecting roof edges. The view up the stair
(`library-gallery-west-entry-03`, df9f4b42) shows the open comb and
screen at the head, the two vertical lights flanking the glass, and the
steel/glass [canopy](west-canopy.md). These photographs are visual
evidence, not build inputs. No name outlines, fonts, logos or photo textures.

- The former SW-only study omitted the entire NW wing and return.
  Restore forms 47/64 and 50/67, not a mirrored copy of the SW volume.
  Fit a dark glazed ribbon with horizontal blades under each upper lip;
  keep the paired narrow vertical openings below. Their spacing and the
  blade and trim sections are architectural estimates, not survey results.
- At the crown, clipping form 60 only *below* the upper sign had left a
  solid panel ahead of the shade fins. Cut the masonry all the way up
  between the ends of 59. Keep 77 above and form the twelve fins, two
  separating ribs and three unlettered volumes. The curtain on 59 has
  14 × 9 panels inset approximately 2.4 m between the stone piers.
  The seven smaller unlettered volumes sit on the leading steel crossbar.
- SW comparison: retain the original double open eaves and the south
  return. The previously blank blue mass visible over the eaves at P4 was
  also the west-facing clerestory of 53: paired openings and a dark ribbon
  now cover *that side*. The narrow blue turn and the further blue glazing
  are still visible. This is a real change at P4, not an identical image.

From the repository root with the frozen terrain spec, calibrated daylight
viewer and export dependencies:

```sh
python world-three/tools/export.py --author world-three/authors/library_sw.py \
  --spec "$TRUTH/library-sw.json" --output "$STAGE/library.glb" \
  --bake-size 512 --bake-samples 32 --bake-light world-three/tools/daylight-a4ccadf.json
python -m pytest -q world-three/truth world-three/review/test_reference_camera.py
```

Start from an isolated copy of the [painted west stage](west-paint.md).
Only replace `library.glb`. The baked receiver list, seed and light settings
stay fixed; rebake because the surrounding geometry participates in Cycles.
Do not copy the old indirect atlas, adjust the sun, or alter the walking
surface. Inspect W-F, west, an oblique and the locked south-west guard.
The current offset between the front and rear ribbons reflects the different
setbacks in this camera. The central glass remains flatter than the gallery
reference. Neither device performance nor the surrounding grounds are
evaluated by this slice.

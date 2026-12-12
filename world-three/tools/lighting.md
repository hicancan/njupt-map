# Frozen-light diagnostic: optional indirect map

This is a build-side experiment, **not** a shipping light profile, scene
extension, or change to source materials. Use the exact W1-r3 and P4-r2 author
modules, source revision and context from the pre-lighting checkpoint. No
vegetation, pavement, geometry, camera or material redesign in this pass.

Add `--bake-size 256` to the shop's `export.py` invocation or `--bake-size 512`
to the library's. No flag means the original unbaked asset. The loader needs
the existing Meshopt decoder and KTX2 Basis transcoder, nothing else.
When comparing, load **the same baked GLB** on both sides. The local harness
accepts `capture.py ... --bake off`, `--bake ao` and `--bake on`, reading the
same manifest, shadows and fixed-crop records. The second draw is used for
both sides because on Chromium's WebGPU backend the first submission can
precede the first readable shadow map.

* Objects opt in via `obj["pilot_bake"] = True`. In Blender 4.3.2 the build
  checks UV0 unchanged, unwraps UV1, then bakes only AO and **indirect**
  diffuse without color. Cycles: single-thread CPU, 32 samples, seed
  20261212, no adaptive sampling or denoising, three total bounces (two
  diffuse). These preliminary inputs are a neutral diagnostic, not measured
  time-of-day: toward-sun XYZ [-.45,.86,.38] in Three coordinates, strength
  2.6, linear color [1,.93,.87]; sky linear [.49,.61,.78] × .77.
* The trial viewer uses the previous fixed lighting with sunIntensity 2.6,
  color #ffefd6, hemisphere #e1efff/#d6c5af × 1.65, shadow extent ±46 m,
  PCF 2048², neutral tone mapping at exposure 1. The production owner must
  supply a common stationary light profile before official comparisons.
* Each new linear UASTC KTX2 holds R = AO, GBA = sqrt(indirect.rgb). It
  occupies a glTF occlusion texture, TEXCOORD_1, material extras
  `campusBounce: "gba-sqrt-v1"`. Honor KHR_texture_transform; don't treat
  alpha as opacity or run sRGB decode. Standard readers still consume the
  red AO. The local adapter adds `sample.gba² * diffuseColor.rgb` after AO;
  diffuseColor already contains (1 − metalness). No baked direct lamp or
  direct sky, no second AO on reflected light and no baked base color.
  This encoding is limited to a single unit of reflected radiance per
  channel; inspect the clipped-channel count when changing the key.
* Timing and noise on the 32-sample subset are diagnostic. A visible change
  in the soffit is not proof of overall image quality, mobile performance,
  or compliance with the final lighting specification.

## W1 sample-count isolation

For the same 256² atlas, pass `--bake-samples 128` on **W1 only**. Omitting
it retains 32 samples. P4 is unchanged. The two 128-sample trials spent
15.145 / 15.059 s in Cycles and produced identical 350,936-byte GLBs
(`98550cefbfcf85f49ab324a939e441c2c6edc3089084ab2d74d5bc8e5a3cc520`).
This is 632 bytes *less* than 32 samples: noise also costs texture bytes.

Fixed diagnostic (not the scored W1): position [220.3,-12.98,508.5],
target [223.65,-12.85,504.04], vertical FOV 49°, 960×540, near .1, far
200, crop [410,57,495,98] with exclusive maxima. On displayed 8-bit RGB,
compute luminance `.2126 R + .7152 G + .0722 B`, remove a least-squares
plane in x, y and take RMS. Chrome 151.0.7922.34 SwiftShader WebGPU and
WebGL2 gave the same readings at two decimals:

| spp | off | AO | AO and bounce | mean with both |
| --- | ---: | ---: | ---: | ---: |
| 32 | 0 | 3.09 | 3.85 | 104.71 |
| 128 | 0 | 1.83 | 1.73 | 105.18 |

Both off captures were byte-identical across sample counts on each
backend. The diagnostic only tests this ceiling patch, not the whole scene.

## Match the offline input to a recorded solar key

The first private iteration used a **provisional** bake and the real-time P17
profile at a4ccadf. To isolate the offline correction, use the optional
`--bake-light world-three/tools/daylight-a4ccadf.json`. No runtime edits,
new meshes or material values. Omit this option to reproduce the provisional
bake while diagnosis is in progress.

The profile reads the position, linear RGB and intensity of the actual
three.js lights from the fixed P17 validation harness (15 September 2026
15:15, UTC+08:00, **not** the photo timestamp). It is not an artist's
estimate. An independent check compares the sun vector with a browser
receipt. This records an offline bake for one fixed pair of views; neither
this atlas nor its sun is a dynamic time-of-day solution.

```sh
# Regenerate the checked-in measured profile from a trusted, pinned checkout.
node world-three/tools/read_daylight.mjs /path/to/studev /path/to/daylight/W1.json /tmp/profile.json
cmp /tmp/profile.json world-three/tools/daylight-a4ccadf.json

# Verify the energy and coordinate conversion separately on four white cards.
blender -b --factory-startup -t 1 --python-exit-code 1 \
  -P world-three/tools/check_light.py -- world-three/tools/daylight-a4ccadf.json
python world-three/tools/export.py --author world-three/authors/bookshop.py \
  --spec build/world-three/truth/bookshop.json --output build/world-three/shop.glb \
  --bake-size 256 --bake-samples 128 --bake-light world-three/tools/daylight-a4ccadf.json
python world-three/tools/export.py --author world-three/authors/library_sw.py \
  --spec build/world-three/truth/library-sw.json --output build/world-three/library.glb \
  --bake-size 512 --bake-samples 32 --bake-light world-three/tools/daylight-a4ccadf.json
```

The hemisphere light supplies irradiance, not radiance. The linear dome
is fitted analytically to its diffuse response; see `daylight.py`.
All eight key/fill probes (up/down/east/west) stayed within a maximum
linear-channel error of 0.000017 on the pinned CPU test. This checks
units, direction and color; it is not a visual quality or device claim.

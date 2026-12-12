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

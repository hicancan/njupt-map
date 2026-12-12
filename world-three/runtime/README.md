# Two-camera static checkpoint

Run these commands from the repository root on Linux x86-64. No CDN, COOP, COEP,
Document-Isolation-Policy, or shared memory is required. Build and serve **only**
the static output directory; original observations are never texture inputs.

```sh
npm ci --prefix world-three/runtime --ignore-scripts --no-fund --no-audit
python world-three/tools/export.py --author world-three/authors/bookshop.py \
  --spec build/world-three/truth/bookshop.json --output build/world-three/bookshop.glb
node world-three/runtime/build.mjs build/world-three
# After adding manifest.json (see below):
python world-three/tools/capture.py build/world-three --camera W1 --backend webgl2 \
  --out build/evidence/W1.png
```

Blender 4.3.2 (Linux binary SHA-256
`0dfe9af0f3e67643ecf15327fa5e14e7315f61d1a81afdcafe76a71b1918e2b4`,
distribution revision reported as Unknown, glTF exporter 4.3.47), Node 24.24.0,
Python 3.12 and Playwright with Chromium (`CHROME_BIN` may override its browser).
The npm lock pins three r180, gltfpack/meshoptimizer 0.25.0, esbuild 0.25.10
and the Linux x64 Basis Universal binary in basisu 1.16.3. No npm lifecycle
scripts required. Author modules expose `build(spec: dict)`, in Blender ENU,
metres; generate and pack any PNGs in memory. Export writes a static Y-up GLB
with embedded UASTC KTX2 mipmaps and EXT_meshopt_compression, never an asset in
the source tree. Rebuild with the same pinned workspace to a second path and
compare bytes with `cmp`.

Manifest fields:

* `source_commit`: full source revision. `cameras`: keyed object or array with
  `id`. Copy position, target ([east, up, south]), vertical fov in degrees,
  near, far, viewport [width, height] and optional [left, top, right, bottom]
  crop from the signed pose; never adjust these for composition.
* `models`: array of `{file, sha256, cameras?}`; omit cameras for shared
  assets. Optional position is a world translation, omitted for ENU models.
  `context` can name one `{file, sha256}` triangle-context v1 reference.
* `light`: optional sky, horizon, fog density, sun direction (toward sun),
  skyIntensity, sunIntensity, exposure, shadowTarget and shadowRadius.
* `?camera=P4` uses WebGPU by default with WebGL2 fallback. Explicit
  `&backend=webgpu` refuses fallback. `&backend=webgl2` forces WebGL2.
  The capture tool optionally accepts `--software` (testing-only SwiftShader)
  and `--crop`. It serializes GPU work via /tmp/p14-world-render.lock and
  records navigation timings and the exact pose in a PNG-adjacent JSON.
  These are diagnostic timings, not a network or phone performance pass.

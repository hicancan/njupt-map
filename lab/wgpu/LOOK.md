# Renderer look pass

The renderer does not change the scene input. Vegetation positions and seasons, building shapes, material definitions and water elevations still come from the pack.

- **Canopies** use seven shared crossed/leaning cards with a procedural cutout, one 48-byte record per non-building stable palette crown. The instance keeps the source mesh envelope, rotation and foliage material. Bark stays solid. Cascades and the lake use the cutout too; the scene imports no leaf image.
- **Walls** box-filter the true mortar coverage of the periodic pattern. The mean grout colour survives minification; coarse panel-to-panel variation stays visible after real joints are smaller than a pixel. The shader does not invent a wider joint to hold the line.
- **Water** reflects loaded scene geometry across the largest horizontal water level found in the eager mesh. The colour buffer uses half the frame resolution on each axis and is drawn only when the plane intersects the camera frustum. It clips submerged geometry and omits recursive water; Fresnel mixes the rippled result with the sky. Other water levels retain screen-space reflections and the same sky.
- **Shadows** keep a small contact filter nearby and widen it with view depth and a lower sun. The overlapping cascades are still stabilized. This is filtered shadow mapping, not a measured penumbra model.
- **Sky** uses the real computed solar direction, a cool twilight layer, a directional warm horizon and a dim night field. The weather and star field are not reconstructed from footage.

## Compare

Build a `njupt-twin/1` pack from the data branch and use a registered camera from the same branch's `bindings/cameras/`. Use the exact same inputs, room list and Beijing clock for both binaries (1920×1080 for the supplied observation poses).

```sh
cargo test --locked
cargo run --release --locked --bin render -- --data "$PACK_DIR" \
  --camera "$CAMERA" --time 2026-06-21T10:00:00+08:00 --out comparison.png
cargo run --release --locked --bin render -- --data "$PACK_DIR" --bench --width 960 --height 540
```

When the registered camera sees the dominant lake, add `--reflection-out reflection-buffer.png` to write the isolated pre-resolve render. Alpha marks valid geometry. Do not put footage, any observed frame or private comparison sheets into the renderer or its outputs for web deployment. Camera alignment is independently estimated; a matching pose alone does not establish exposure, scene weather, foliage height or facade geometry.

In the candidate receipt, `geometry_budget` reports logical storage for the loaded vertex, index and crown-instance buffers. Add `mesh_bytes` and `crown_instance_bytes` for the new size, and add `mesh_bytes` and `legacy_foliage_bytes` for the previous representation of exactly the same geometry selection. It excludes driver allocations, texture memory and alignment. Draw counts include the separately culled crown and reflection passes. Compare compressed deployment size using matched `build-web.py --report` outputs, not raw screenshots or pack transfer bytes.

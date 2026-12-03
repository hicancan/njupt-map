# Building and checking the twin pack

From the repository root:

```sh
uv run python -m src.twin --out build/twin
uv run python -m unittest discover -s tests -p test_twin.py -v
blender -b -t 4 --python-exit-code 1 -P src/twin/blender_preview.py -- \
  --dir build/twin --building 仙林/教3 --out build/twin/jiao3.png
```

The pack keeps the layout specified in `twin/README.md`. Vertex welding is per
mesh and compares all 16 encoded bytes. A split UV, normal or ambient-visibility
value therefore keeps its own index. Ground patches are dissolved by material
**and elevation** before a 0.25 m topology-preserving simplification and clipping
on the fixed 256 m grid. Coarse buildings combine contiguous cap prisms sharing
a footprint, union coplanar footprints at the same base/top, and simplify each
outline to 0.65 m. Real height changes and courtyard rings remain; detailed
geometry uses the authored grammar without this silhouette simplification.

Ambient visibility is an analytic bake in the vertex AO byte. Ground-contact wall
vertices receive less light; inside a courtyard this is weighted by height against
its effective width (four times area divided by perimeter). Downward-facing soffits
receive reduced sky light. On a section-local window the back of the reveal is
darker than its projecting frame, retaining any stronger authored shading.
Shared components always retain their own AO; ground surfaces receive full sky
visibility. This is a local approximation, not a campus-wide light transport bake.

The Blender CPU preview reads and instances the compiled mesh buffers directly;
no OBJ intermediates, photographs or bindings are needed. Pass `--eager-only` to
inspect initial loading before detailed chunks replace their tagged buildings.
`--eye` and `--aim` accept east/north/up offsets in metres relative to the named
building's centre; `--radius`, `--size W H` and `--samples N` control framing and
render cost. The diagnostic shader displays base material, roughness, metallicity
and baked AO; it is not the interactive renderer.

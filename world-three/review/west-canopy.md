# Library · west entrance canopy

The entry in [gallery image 3](https://lib.njupt.edu.cn/gsfm/list.htm)
(`library-gallery-west-entry-03`) and the [2016 stair
view](https://www.njupt.edu.cn/2016/0411/c215a100642/page.htm)
(`library-36-steps`) show twelve projecting black ribs, slim crosspieces,
a clear glass lip ahead of the steel and open air over the landing. Gallery
images 1 and 2 show the lateral reveals against the curtain and a shallow
edge below the lower sign, not a solid extension of the side wings.
The distant front view suggests roughly 104/135 of the central curtain span;
model three quarters, not the apparent width of the lip in a near perspective.
Eleven bays, three glass lights in depth. The latter subdivision, beam sections,
glass gauge and tint are estimates, not measured dimensions. No photo texture.

The source is the host's `terraced_atrium` and its existing terrain transition.
Use the forward limit of 45 (E 61.099041 m), and +9.80…10.20 m section of its
cap 62. The old proxy ends at E 64.887825 m. Keep this as a transverse bearing
and continue **overhead** across the remaining 2.211147 m to the west plane
of 59 (E 67.098972 m). The resulting 5.999931 m projection bridges a gap in
the coarse forms; it is not a measured 6 m overhang. Centre the roof on 59.
The lowest steel clears the +5.22 m landing by 4.58 m, glass by 4.906 m.
No proxy wall, column, new walking triangle, stair material or light is needed.

From the repo root, run
`PYTHONPATH=.:world-three/truth python -m unittest test_west_canopy test_entries`.
The checks use the actual projected forms and the same resolved stair datum as
the terrain, reject an obstructing low canopy and compare two emission passes.
For packed checks run the normal library GLB export twice against the same
spec and compare bytes. Only `Library / canopy-glass` should have
`alphaMode: BLEND` here; it does not receive an opaque AO atlas. Review both
the locked west axis and an underside approach, not just the distant silhouette.

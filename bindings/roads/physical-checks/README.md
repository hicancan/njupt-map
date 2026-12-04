# Physical surface acceptance: projected metres, not a material sampler

Rebuild with the locked twinview compiler, the original site author data, and
the **paired**, unchanged wayfind south gate → main road → library exterior
entrance 02 path; do not simplify it or substitute a convenient route.
For this snapshot the map inputs match 0ba98ad, combined engine 1f572c2,
pack SHA-256 dbb9f5dc0cb181ff6f27af433e2f9fddee13654d2504f0ecc1d92f75ffc3aa06.
Only eager instances with flags exactly 0x0004 carry physical triangles.
The byte cost versus the same visible scene with no walking support is
+680,408 first-range bytes; all other compressed sections are unchanged.

From the map repository, using the locked Python environment (set
TWINVIEW to the engine checkout and ROUTE to the paired wayfind result):

```sh
PYTHONPATH="$PWD:$TWINVIEW/compile/src" python "$TWINVIEW/tests/physical-support-source.py" source-domain.wkb src.twin --out build/physical-proof
PYTHONPATH="$TWINVIEW/compile/src" python "$TWINVIEW/tests/physical-support-audit.py" build/physical-proof --domain-wkb source-domain.wkb --out topology.json
PYTHONPATH="$TWINVIEW/compile/src" python bindings/roads/audit_support_footprint.py build/physical-proof source-domain.wkb "$ROUTE" > footprint.json
```

The encoded sheet has 105,402 upward triangles, 91,212 indexed vertices, and
4,352 local cells. No flipped, zero-area or overlapping face, nonmanifold edge,
or interior T-junction was found. Distinct heights on two sides of a real
riser are intentional. Route, west stair, water, and material-removal tests
are separate from this mesh topology audit.

After excluding a 5.525 mm band around the unquantized source boundary, the
283.557 km² projection still shows 0.396035 m² less and 0.426199 m² more
support. These are not holes in the interior tiling: at-grade footprints,
shorelines and other true source boundaries are rounded to binary XY. None of
the residual polygons survives a further 5 mm inward buffer. Neither group
intersects the 0.24 m-wide radius around the frozen route or either water
mask's 5 cm interior. Closest residuals are 19.254 m and 33.477 m from the
route. The largest **pack-boundary to source-boundary** distance is 9.822 mm
at a context-building footprint. In the reverse direction a projected TIN
coordinate at (1536,480) is 50.088 m from the nearest encoded boundary:
the source overlay includes a 53.86 m long, virtually collinear ring of
area 5.41×10⁻¹³ m². Both source and pack support the entire 25 cm disk there.
The raw Hausdorff value is preserved in the machine-readable result; it does
not mean a 50 m wide hole or that the original survey is accurate to millimetres.

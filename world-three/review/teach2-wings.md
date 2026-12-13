# Zhi Xing (教2): the teaching-area view

The teaching-area eye faces a flank of 教2. The previous author dressed the
south recess but left both low wings as guide lines. In the wing variant,
broad divided classroom windows stop at paired, much narrower vertical strips
on the east side. The south end has a small dark square grid rather than a
continuation of the classroom glazing. A low flat blade shades the recessed
glazed entrance above the /04 approach.

- **Registered:** forms 176/177, the first five intervals of the storey schedule,
  the /04 point, and stair cores 9 and 10. No footprint change. Keep the six-level
  connector (178), existing south gallery and all three roof caps (179–181).
- **有证据:** the light east pier rhythm and a dark three-by-three pocket group
  per floor on an end wall, per the existing observations in
  `twin/buildings/教2.json`. No new reference or reserved image was used.
- **推断:** fitting those apertures to a particular return, extrapolating the
  other bays, turning the stair cores into externally visible vertical lights
  and associating the existing canopy recipe with the projected wall position.
  The canopy is a 6 by 2.6 m cantilever; its underside is 3.1 m above the seat.
  It adds no columns in the approach. The inset glass is not a new passage.
  Per-part status and rationale live in `authors/teach2_south.json`.

For the pilot build, pass `build_teach2(scene, teaching_wings=True)` to the
existing `authors/teach2_south.py` exporter **in place of** the original
`teach2-south.glb`, preserving its transform. The default is the south-recess
control. The geometry tests compare the untouched groups byte for byte,
check wing extents and canopy clearance, and reject a misplaced /04.
The fixed teaching-area, south-notch and /04 views are useful diagnostics;
only a deployed `/world/next/` comparison can establish visual improvement.

# Building six: evidence-only checkpoint

This branch keeps all eight existing outdoor entries unchanged. The author-layer storey spans are inferred model offsets, not a field measurement. No new indoor plate, portal, room door, route, or walking surface is published.

## First-storey entrance comparison

Three exterior platform or parallel-line marks on the first-storey drawings can be compared geometrically. Such a mark neither identifies a threshold nor shows that ordinary visitors enter there. `entrance-candidate-report.json` records the nearest and second-nearest marks for each of the eight existing entries, in both views. The fields for a verified visitor threshold and its distance intentionally remain null. No mark moves an entrance, cuts the building shell, or becomes an edge.

The public [university visitor event notice](https://yzb.njupt.edu.cn/2025/0829/c7797a287980/page.htm) supports the ground-floor auditorium as a visitor destination for that event. Its reference to the south entrance means the **campus** gate, not a threshold of this building.

## Fifth-storey circulation

`floor-5-circulation-evidence.json` records only the corridor and stair-landing types recognisable in the three fifth-storey source views. It identifies the source bytes by their filenames and SHA-256 values in `source-inventory.json`. Multiple views or drawing variants corroborate a depiction; they are not a site survey, evidence of public permission, or proof of a continuous route. No lift, numbered room door, or arrival test is claimed. Plan coordinates, invented georeferencing, and the photographs themselves are not distributed.

A reviewer with access to the private originals can independently inspect the printed symbols and rehash the source bytes. A checkout can independently verify the evidence references, compare the entrance registry and compiled output, and assert that there are no new indoor edges. Neither check verifies on-site access or a first-person walk to the fifth storey. The unregistered platforms are intentionally evidence only.

## Reproduction

From an installed checkout, run `PYTHONPATH=. python bindings/6hao/exterior_registration.py`. With the owner's private three-symbol observation receipt (no images), run `PYTHONPATH=. python bindings/6hao/entrance_candidates.py /path/to/exterior-apron-observations.json`. The committed report records the receipt SHA-256. The normalized photographs and the owner's observation file do not ship.


## Floor-local schematic fit

The same exterior comparison also runs a four-parameter similarity, not a free
affine or perspective warp. Raster Y is flipped once; one positive scale and
one rotation preserve relative distance ratios, turn order and handedness in
floor coordinates. Four end-face controls determine the primary fit in each
view. The three held-out corners are never fit controls. The fitted scales are
0.16417 and 0.16582 metres per normalized pixel; the held-out corner RMS is
2.166 and 1.989 m respectively. These are drawing-to-shell residuals, *not*
room-level survey accuracy or evidence that a first-person body can cross an
entrance. The old 0.25 m figure is a runtime geometry-join condition, not a
criterion for accepting a schematic floor layout. A second, explicitly named
six-control fit and the older affine/projective comparisons remain reproducible
for sensitivity analysis. No portal, room target or access right is created by
fitting the shell.

### Ground-floor public auditorium: model discontinuity, not a new link

The two views show swing marks on the assembly hall's foyer and a band of
parallel exterior lines. Fitting the *centres between jambs* in both views
places the exterior foyer symbol 1.74 and 1.42 m from the same registered
point. One inner hall threshold lies more than 5.6 m inside the mapped shell
in both fits (the two projections differ by 0.19 m); another lands outside
the mapped shell in both. The latter is not corrected by clamping to a wall.

Both sides of the support calculation use the **same** authored terrain.
The building floor uses the lowest terrain within its footprint, −18.518135 m;
the terrain at the exterior registry point is −18.087303 m. The resulting
0.430833 m difference exceeds both the 0.30 m graph join and one body step.
The marks indicate an exterior change of level, not its surveyed rise, sign,
landing elevation or a ramp at the registered point. Moving the registry,
raising the physical limit, or interpreting the modeled difference as a field
measurement would all create unwarranted reachability. No route has been
published here. A direct height measurement or corroborating terrain/landing
geometry can resolve the mismatch.

Run `PYTHONPATH=. python bindings/6hao/auditorium_support.py` for the grade
calculation. An owner with the optional receipt named and hashed in
`auditorium-support-audit.json` can pass its path as the single argument to
recompute the two-view comparison. Photo references remain filename/digest
only; the click receipt and original images are not distributed.

## Common shell checks across all five pictured storeys

Ten photos were compared using the **same** four end-face landmarks for
fitting and two independent street-side corners for checking. Only the
exterior strokes are used. For the upper views the intersections are
estimated on short parts of each face rather than on a drawn column itself.
The normalized raster widths and comparable residuals are recorded per view in
`storey-shell-audit.json`. The paired street-corner RMS in metres by level is
**1.276 / 1.539 / 0.338 / 1.074 / 1.029** (2 / 2 / 1 / 2 / 3 views).
These are against the mapped shell, not a field survey. The 1F statistic above
with *three* held-outs also includes a re-entrant corner; it is different by
design. Overlaying envelopes is not a way to connect different floor strips
through a roof, void or unsupported level change. Recompute with
`PYTHONPATH=. python bindings/6hao/storey_shells.py <private upper-storey receipt>`.

The photographed plans are not equally informative about room numbers. F1–4
give use labels and wall/door marks; they do not give a complete numbering
scheme. The numbered F5 drawing has all 22 distinct labels in the requested
522–543 interval **and other labels outside it**. Several numbers identify
different openings on the same enclosed room. Counting labels is not a count
of distinct rooms or a successful route. The lower four storeys are not
relabeled by extrapolation from F5. See `door-label-coverage.json`.

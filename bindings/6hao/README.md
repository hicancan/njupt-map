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

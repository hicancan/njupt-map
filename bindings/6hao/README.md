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

### Ordinary public-side venue positions (1F–2F)

The existing 中兴报告厅 keeps its original label position. Its two-view,
in-shell **inner** foyer threshold is a separate schematic arrival input. The
out-of-shell alternative is absent. Both second-storey sources independently
name 中会议室 and 大会议室 and draw two openings at each on the shared corridor.
They are distinct places, not aliases for the first-storey auditorium. The
two estimates for the four threshold centres differ by 0.47, 0.52, 0.60 and
0.87 m. Each map point is the mean of those two independent metric projections
from the four-end-face similarities. These are venue POI/threshold points, not
drawn room interiors; no room numbers or directions are invented.

The existing authored places layer owns each venue identity, label location,
parent floor and optional `corridor_arrivals`. The builder accepts only
distinct finite in-shell points on a declared floor. It submits them as
explicit destinations (no fabricated room polygons) **only when that floor
has an authored walking surface**. Wayfind's campus-component test must still
succeed before the client sees the venue as a routing target. Until that
happens, ordinary clients retain their building target: a building arrival is
not a doorway arrival. No global collision, slope or join tolerances change.
The two second-storey sources are bound by their existing filename/digest in
`source-inventory.json`; the owner's private arithmetic receipt
`6hao-meeting-marks-20261204.json` has SHA-256
`4304f76fdc898a8a39c46afd806679fe061f7f42d469345d6b7111547cc8a901`.

An owner can reproduce every ordinary stop and the two new label positions
with `PYTHONPATH=. python bindings/6hao/venue_stop_replay.py <hall> <upper-shells> <meetings>`
using those three checksum-verified, image-free receipts. It reports
between-view disagreement and compares the metric mean with the **seven
decimal** WGS84 author encoding; centimetric encoding agreement is not
centimetric field accuracy.

### Walking surfaces, stances and limits

Two author floor polygons now contain **only** the photographed common foyer
on 1F and the frontage of the two meeting rooms on 2F. Their
`coverage: partial` does not say that an unobserved region is a room or an
impassable wall. Both drawings contribute to each shape. The foyer is clipped
to the existing shell rather than extending the building to suit a drawing:
34.57 m² of the unquantized overlay fall outside. The serialized partial
surfaces cover 74.14 m² and 56.57 m². No room interiors are included.

Each source record now distinguishes its `threshold` (the diagram jamb
centre) from the explicitly observed `stand` in the common area facing the
door. The navigator only uses the latter. The five stand-to-edge clearances
are 1.17, 1.15, 1.15, 1.18 and 0.89 m, each exceeding the 0.258 m body/rounding
disk. The 21.57 m line connecting the four 2F stops in order also fits with
the full disk. The adapter rejects an off-surface foot, a foot across a wall
or an endpoint displaced by the solver: it cannot use a nearest-point fix as
a claim of reachability. Two receipts held by the owner can independently
reproduce these observations, `6hao-ordinary-shared-surfaces-20261204.json`
(SHA-256 `e306772c598e90d6924d829c1be639149f80a59ed87ef7f787b01851409947db`)
and `6hao-ordinary-side-stances-20261204.json`
(`7af303d1713f5780f4b4e55bc1668b96e516e67509c73b08f9df9f43317c8e77`).

Do not equate those horizontal measurements with an outside arrival. The
existing 02 point is 0.0033 m from the registration-clipped foyer edge,
but the support gap is 0.430833 m and the point has no registered physical
aperture. The published graph thus has **zero** indoor nodes in these two
parts: the graph compiler correctly prunes disconnected components. In the
published v5 world twinview 044259a builds a native floor's Z only from
released graph nodes. Testing 11,120 grid positions per floor yields zero
native stances on both, despite the new partial model polygons. No manufactured
graph nodes, globally relaxed steps or smoothed pretend ramps are supplied.
A future runtime can take signed storey support from the authoritative model
even if a walking component is isolated; an exterior-to-door route would
*still* require its own corroborated threshold/landing and connected public
circulation. A partial model is not an evacuation or accessibility guide.

The genuine release adapter also rejects an on-floor follow on both test
levels with `unknown walking route floor`; a projected map marker is not a
route. To reproduce the horizontal evidence without reading photographs:
`PYTHONPATH=. python bindings/6hao/shared_surface_replay.py <upper-shells> <surfaces> <stances>`.
This rebuilds the two patches from their paired edges, clips the foyer at the
shell, checks seven-decimal encoding, and traces the standing-body envelope
between the four observed second-floor points. It does not emulate a graph
arrival or first-person success.

Two independent 1F editions also distinguish an exterior tread bank from
the foyer doorway. At source column 1980 both have seven tread strokes (six
graphic intervals) and a crossing arrow. That is evidence of stairs, not
seven surveyed risers or a signed field elevation. In these registrations
the near edge is 3.28/3.12 m away from the unchanged front entrance, the far
edge 5.09/4.88 m. Neither the current last 2.85 m outside graph segment nor
the two adjacent graph segments cross the drawn band. Dividing the model's
0.431 m seat difference into treads at the entrance would put those steps in
the wrong place; smoothing terrain through it would turn stairs into a ramp.
No such geometry or route was generated.

### One ordinary common stair and its landings

The same stair and its adjacent shared entrance to the flight are actually
drawn on all five levels in ten source images (2/2/1/2/3 views). Each level
retains its own measured footprint, not a copied plan; their five-way
intersection is 8.09 m². Paired-view centre differences are 0.24, 0.99, n/a,
1.53 and 1.25 m. The level-3 photo has no independent second edition.
Registration precision in centimetres is not claimed.

Only the common strip beside the stair is represented upstairs, not whole
room wings or room interiors. The second floor includes the visible shared
meeting-room corridor up to this landing. All four meeting-room stops and
the landing remain in one component after subtracting a 0.258 m standing
body from the walking area. The 1F auditorium foyer and this common stair
are separate patches (a MultiPolygon); they are **not** silently filled or
joined. No lift, accessible ramp or measured street-level doorway follows
from the presence of this stair. The stair-side exterior symbol in both 1F
views is over 20 m from the closest registered entrance; it was not snapped.

For independent source reconstruction run:
`PYTHONPATH=. python bindings/6hao/shared_stair_replay.py <upper-shells> <stair-marks>`.
The latter is the owner's `6hao-shared-stair-landing-20261204.json`, SHA-256
`846922d9cd7103f278660bb9fcd2f8be9e3f29be5941d09f6ec10b1db7981a1d`.
The source-measured common contacts are 1.95, 1.41, 1.44, 1.59 and 1.78 m
wide. The audit rejects a solver contact on the blind back of the stair:
the serialized core and plate share their actual vertices to prevent tiny
off-side slivers. Measured predicates are in `shared-stair-audit.json`.

The Wayfind author audit produces exactly the four *adjacent* stair spans
1–2, 2–3, 3–4 and 4–5 for this one shaft. In the released campus component,
however, **none** survive the independent exterior-connection checks. The
eight original door coordinates, the release graph and ordinary outdoor
destinations are unaltered. The preceding 74.14/56.57 m² figures describe
the original traced venue portions, not the area of these larger patches.

### One pictured passenger lift, not an inferred second bank

The university's [three-campus passenger-lift maintenance tender, equipment
table 26–27](https://zbb.njupt.edu.cn/cms/contentwh/download.htm?attachmentid=e00747a165454d5abf31210af38f11f7#page=4)
lists east and west passenger lifts for this named building, each with six
reported stops. That is corroboration of **use**, not the geometry or live
service state. Ten pictured first–fifth-storey plans independently show the
marked cabin and a door opening to the common landing beside the ordinary
stair traced above. Only that one evidenced lift over these five pictured
levels is represented. Neither the blank neighbour bay, a sixth landing nor
accessibility from the street is inferred.

The repeated bounds give 1.48 m² of all-five overlap. Each marked opening
is 0.99–1.05 m wide on the schematic (not a field-verified clearance); every
Wayfind candidate lies within 3 mm of the corresponding jointly digitized
threshold segment. This last number measures serialization and contact
choice, not survey accuracy. The five waiting strips each share a body-clear
component with their staircase, with no walk through the shaft. The author
graph constructs 10 possible passenger-lift floor pairs and the same 4
adjacent stair spans; the formal campus release still has no building
interior node, so none is reported as exterior-to-door success.

Run `PYTHONPATH=. python bindings/6hao/shared_lift_replay.py <upper-shells> <lift-marks>`.
Private image-free marks: `6hao-common-passenger-lift-20261204.json`,
SHA-256 `7892f8f076372d64d29f0a0815274452b5bae4bc10fbc4748abd66d06f9e9319`.
`shared-lift-audit.json` reports per-storey opening widths, source uncertainty,
shared-patch connectivity and the measured solver-to-landing residual.

### What this feature branch does and does not deliver

| Level | Pictured plans | Named ordinary venues with matched door/standing pairs | Stair/lift on common frontage | Formal outside-to-door routes |
|---|---:|---:|---|---:|
| 1 | 2 | 1 venue, 1 pair | 1 / 1 | 0 |
| 2 | 2 | 2 venues, 4 pairs | 1 / 1 | 0 |
| 3 | 1 | 0 | 1 / 1 | 0 |
| 4 | 2 | 0 | 1 / 1 | 0 |
| 5 | 3 | 0 | 1 / 1 | 0 |

Lower-storey diagrams do not give a complete official room-number
correspondence. The numbered fifth-storey drawing does show each of the
22 labels in the owner's 522–543 interval; labels are not necessarily 22
distinct enclosed rooms, and no per-door destinations for that slice are
included. Building arrivals, tests started inside an isolated working
component, and out-of-scope destinations are never counted in the last
column. The branch includes neither private-source images nor room interiors.

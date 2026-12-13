# World Three pilot

This branch is an isolated comparison, not a replacement for the published
world. Source geometry is pinned to njupt-map commit
`84e6b7a96ea00ffe655516219d68446366c33663`. Build results belong in
`build/world-three/`; commit author scripts, schemas, and tests, not GLB, KTX2,
photos, frames, or review images.

## Checkpoint 1 — two views only

Build the bookshop approach (W1) and the library southwest corner (P4). Use the
same eye, view direction, field of view, crop and real references as photo-match
volume two. Supplemental close views can show construction details but cannot
replace either fixed view. The owner decides after seeing real / 1.0.26 /
candidate side by side. If either remains materially unrecognizable, report
specifically what is missing, preserve the rejected result, and do not extend
the route before review.

## Shared inputs and outputs

- Read authored layers and the existing projection helpers; no duplicate
  survey, terrain or road source. Keep the meters-based origin/datum pinned.
- Blender authors create objects in campus-local East/North/Up coordinates via
  `build(spec)`. glTF and browser vectors are East/Up/South. Record the
  render/voxel cell origin and camera conversion explicitly and test controls.
- Original material parameters may include measurements sampled from privately
  reviewed observations. No source image pixels, cutouts or projected textures.
- Build manifest enumerates immutable source IDs and hashes, tool versions,
  uncompressed/cold bytes, cells and camera poses. Two clean builds at the same
  pins must produce byte-identical deployable outputs.
- This branch does not own the live page. StuDev's separate `/world/next/`
  should run without COOP, COEP or Document-Isolation-Policy once P17 verifies
  the page, browser backends and Android embedding; do not change `/world/`
  headers or existing uses of SharedArrayBuffer.

## Stage budgets and handoffs

- Initial 25-minute budget per author; use remaining time to resolve measured
  evidence or contractual blockers, not to increase scene scope. Persistent
  runtime/build lane: 25–35 minutes to a functioning first checkpoint.
- Integrate, run the two frozen shots, compare the visual results, and stop
  for the owner's decision. Keep checkpoint state and open work here.
- If approved for phase two: first useful 30 m desk view within 5 s, mean
  frame throughput at least 30 fps on a representative phone with frame-time
  distribution reported, full cold trial transfer at most 30 MB. Browser
  emulation is not handset proof. Confirm both WebGPU and WebGL2.
- Keep place matching, structural hits, and unaided recognition separate.
  Preference tests add two independent questions; see [review protocol](review/README.md).

## Observation and lighting loop

1. Lock the real view, note known camera mismatch, and collect frontal, side,
   and oblique observations where sources exist. Record measured scale / color
   / bay spacing, confidence, and the source coordinates. A missing angle is
   unknown, never an invitation to fill it in from a different building.
2. Run Blender in background mode with the pinned bpy environment; render a
   stable camera and lighting setup, compare privately against the real view
   and current baseline. Pick the single largest supported difference.
3. Change only that difference, render again, and write what got closer or
   regressed. The author reports observed differences; fresh P17 reviewers
   independently score. Stop at the checkpoint if there is no clear gain.
4. Initial draft budget is 25 minutes. Cap each component at 2–3 hours total
   across iterations before recording the next decision. Push small verified
   steps to this branch; store the active hypothesis and next experiment here.
   Keep original rendered evidence under the build output. May commit a small
   renderer-only preview for each iteration with file SHA and decision notes;
   no source-photo comparisons, hidden review material, GLB or KTX2 go into Git.

Adopt the editable-geometry and independent-reference workflow, not the
external case inputs, from [Realsee's tutorial](https://github.com/realsee-developer/realsee-astra-blender).
Use existing njupt-panorama observations for camera and scale checks, and do
not invent a point cloud that we do not have.

The lighting pilot is a second-UV lightmap A/B on the bookshop arcade and
library overhang. Bake indirect diffuse / occlusion with pinned headless
Cycles, frozen device, seed, settings, and disconnected UV islands with
mipmap-safe padding. Do not bake a second direct sun into the scene or count
ambient darkening twice. Keep PBR albedo separate; the live renderer retains
dynamic directional shadows and skylight. Verify the actual fallback renderer,
byte reproducibility, and texture transfer cost before rolling out a bake.
See [Cycles baking](https://docs.blender.org/manual/en/4.3/render/cycles/baking.html).

Use [Verdant Forest](https://verdant-forest.lexn8.chatgpt.site/) as a visual
and instancing/LOD reference, not as a promised performance budget for this
different scene. Do not import its assets or populate the rest of campus before
the approved checkpoint.

### Pending building shells

The scene builder takes the footprint and height from `map/layers/buildings.geojson`.
For unmodeled campus buildings it splits the original wall plane into bands using
the raw registered `levels`: an explicit count of N yields N−1 internal guides.
The guides are evenly spaced above the building seat; they are not measured floor
heights. One floor or no count produces an unmarked wall. The district-context
layer outside campus is not part of this policy. A gate or canopy attached to a
building is not a replacement for its shell.

Use `truth/context.py:proxy_features` to select full footprints before bucketing
them into streaming chunks, then `proxies` to emit the existing indexed geometry
and material groups. Pass the full building IDs actually replaced by authored
models; legacy `twin/buildings` wall/roof color records are optional and never
exclude a footprint. The ordinary renderer uses the serialized groups; no
runtime floor-line shader, extra draw per floor, terrain change, or collider.

### Round Hall south study

The isolated South Gate stage accepts `--with-round-hall` to replace only the
Round Hall proxy with its own Blender GLB. It reads the existing height
intervals and footprints of 13 mapped forms, retaining the chord vertices of
the south arc. The registered storey schedule sets the elevations of the
three main window belts and the upper window course. Window heads, transoms,
recesses and piers are modeled depth, not pixels painted onto the shell;
their sizes are appearance estimates stored in the author recipe, not survey
or collision data. The parapet and roof box use the existing rust-red
material on the two registered top forms. The gate portal, its supports and
the old high canopy keep their own model.

Evidence: linked South facade, junction and roof context in
`m1-south-corridor-evidence@0ebb01e`; the fixed south frame and the official
gallery's south oblique show alternating pale edges and dark blue bands.
The official lake-oblique frame confirms the separate red rooftop box and
the exposed, ungated lake-side portico; it is not used to copy the same
window pattern around the entire building. The unpublished opposite sides
remain neutral registered massing. Neither a historic entrance alignment,
lake-side eye nor the still-blocked left white wing is signed by this build.

```sh
python world-three/tools/build_south_gate.py --with-round-hall \
  --pack /path/to/1.0.26/world.pack \
  --profile /path/to/nmwai-p17-framing.json \
  --out build/world-three/south-gate/r5
```

Build with the pilot's Blender 4.3.2 and locked runtime/asset dependencies.
The stage is a fixed-eye comparison: it does not change collisions, lighting,
the deployed scene or any photographic textures.

### South forecourt finish

Add `--with-plaza-paving` to the South Gate stage command for the foreground
stone treatment. It selects the existing protected basin apron and adjoining
through-path, uses the shared 0.60 m square paving pattern and 8 mm joints, and
projects the appearance in the basin's east/north plan frame. The longitudinal
dark inlay placement and gray finish are visual estimates from the already used
`xl_gro_nmwai/b` frame, not surveyed geometry. The existing transverse strip
remains a separate warm material; the coping is neither of those bands.
No ground triangles, grading, collision, models, or camera change. Only the
existing dry material faces receive the optional finish; the multipart clip
preserves cutouts. The comparison renderer uses the same anti-aliased paving
code as the M0 shop, with no photographic pixels or new texture requests.

### Qiu Shi south study

Add `--with-teach1-south` to replace the teaching wing placeholder in the
same frozen South Gate stage. The teaching wing uses the five storey heights
on the original building record and the existing south window sizes and bay
rhythm from `twin/buildings/教1.json`. It has real recessed glass, horizontal
spandrels and slender pane separators. The registered roof outline holds the
projecting eave and an open courtyard. The scene does not add gates, stairs,
the west magnolia entrance, an exhibition pavilion or a new collider. Untested
sides retain the mapped neutral wall planes.

Evidence: the already-used South Gate image and the already registered
south-facing-massing assertion in `9fa72d8`. The new window reveal depth and
end wall trims are rendered estimates, not surveyed sizes. No reserve or
other new photo was opened; the r7 images are fixed regression only. This
does not change the live asset lock, terrain, gate or Round Hall.

### West gate booth

Add `--with-west-booth` to the frozen South Gate stage. The existing west booth
plan, roof, and collision stay in place; only the finish changes. The blind
east recess in the main frame carries a wider blue window group and a painted
kickplate. The frame uses original small ivory ceramic with square joints.
No façade is made emissive and sun, fill, white balance and exposure stay
exactly as before; this is not a global color calibration. Use only the
already-used south reference. The east booth and unused views are unaffected.

### Qiu Shi west approach (diagnostic)

Use `--with-teach1-west` together with `--with-teach1-south`. The existing
west wall spans use the registered five storeys and the authored bay rhythm
under the same roof; the south-facing windows stay untouched. A diagnostic
`teach1-west` view has its feet on one registered approach spur. This is not
the original camera of the already-used panoramic tiles. With the older
model loaded at this exact diagnostic pose it is a controlled model-only
comparison, not a photo resection or a blind holdout.

The west approach route joins original ways from the junction at 072 to a
point 2 m before the registered 教2 endpoint. The receipt checks graph
continuity and sampled ground support only; do not use it to sign a walking
run or an open entrance. The photo shows a flat canopy over a recessed blue
glazed entry and short steps/ramp, but is not yet uniquely tied to a mapped
door. Keep the portal unplaced instead of cutting a speculative passage.

### M1 teaching court: Zhi Xing south recess diagnostic

The optional `build_south_gate.py --with-teach2-south` swaps only the Teach2
proxy for the individual author model. It reuses forms 176–181, the registered
seat and six-level schedule (five levels on the low wings). The roof caps and
south recess remain inside the mapped profiles; the upper window bay dimensions
are author estimates and not a resurvey. Only the three visible upper levels of
the recessed south wall are dressed; the wing returns, lower wall, other faces
and door /04 are not verified. The remaining walls keep the shared floor-guide
style at the registered levels. No door, route, collision or lighting changes.

Comparisons use `teach2-south-notch`, the same diagnostic eye on way 1233 both
with and without the optional model. It is not the reference panorama's pose.
The two approved crops in `dc57389` are one capture; use them for author
reference only, not blind evaluation. The old fixed `nmwai` camera stays frozen.

### Teach2 /04 exterior controller handoff

Build `2a1da50` with the gate flags above **and**
`--with-teach1-west --with-teach2-south`. Then run the route audit from the
handoff source against that build directory, using the exact same pack and
profile:

```sh
python world-three/tools/audit_teach2_approach.py --pack "$PACK" --profile "$PROFILE" \
  --build "$GATE_STAGE_BUILD" --out build/world-three/teach2-exterior.json
```

The receipt locks each stage file, the source commit, input hashes and exact
waypoints. Coordinates are east/up/south metres; waypoint Y is the support
surface, not eye height. The stop is 2 m **before** door /04. The route check
clips dry emitted triangles to a 0.35 m radius strip, tests continuity along
the centreline and checks a 2.0 m body against known mapped obstructions.
The receipt is static geometry, not permission to walk service ways, proof
an unobserved canopy is clear, a product-controller walk, or performance
sign-off. Do not mix these hashes into the runtime solar A/B stage.

### M1 east teaching corridor (outdoor fork only)

In a **separate** output directory, add `--with-lecture-court` to the fixture
flags above to extend its context around the recorded outdoor trace.
`audit_lecture_court.py` uses the same `--pack --profile --build --out` options
as the Teach2 approach audit. It records the finished asset hashes, known
ground/obstructions, and the registered low lecture block separately from
Teach2. The two mapped routes are independent fixtures: the r10 /04 package
and its checksums do not change.

Start at the 1246/1247/3986 joint, go east on the mapped service approach,
north on the east sidewalk, then west on 1264/1263 to the 4061 fork. Keep the
service classification in the receipt; this is not a claim of a
pedestrian-only path. The stop excludes the /02 entrance spur. The existing
map proxy is a placeholder, not a survey of the hall, door or interior.
Both camera frames are diagnostic, not photo-aligned or held out.

To compare the existing lecture-court route with the *labels* in the pedestrian
network, run `audit_pedestrian_join.py --pack "$PACK" --out path.json`. Strict
means joins at exact stored vertices of outdoor footpath-like ways (including
steps and crossings); near lines, intersections without a node, and entrance
spurs do not establish a connection. The report separately tries a 070-only
projection (up to 1 cm) as an audit, not a route change. The shared-service-strip
measurement uses the authored 5 m flat-capped service width. A route returned
in that second check does not establish a separate walkway or legal access.

### M1 Teach3 southeast junction (map-only diagnosis)

Reuse the unchanged lecture-court stage and its receipt. Replay 1263 in
reverse from the 4061 fork to its exact join with 1264. It is not extra route
mileage. The diagnostic stops at that outdoor node; neither entry spur 3968
nor registered entrance 01 is a target. The two camera views add no assets
or field evidence. Existing proxy floor bands are floor guides, not windows;
the map's six storey heights and the four formed volumes are reported
separately, without assuming the higher inset block applies at the corner.

```bash
python world-three/tools/audit_teach3_corner.py \
  --pack "$PACK" --build "$LECTURE" --receipt "$LECTURE/receipt.json" \
  --view-stage "$CORNER/stage" --out "$CORNER/receipt.json"
```

Create the output parent first and use an empty stage destination. The tool
requires the passed lecture-court receipt and stage file hashes to match.
Only the camera manifest of the copy changes; capture using
`teach3-from-court` and `teach3-from-east`. These are diagnostic views, not
photo alignment, held-out reviews, proof of field paving, or controller
sign-off. The spur enters a mapped building form; do not cut an opening
or include it in a formal walk until the door and ground evidence is cleared.

### M1 South Gate fixed eye: Round Hall glazing

At the used South Gate exterior eye (not a held-out view), the south arc
has three stacked blue-gray window bands. Hand-author two silver rails
and adjacent thin mullions in each band. The upper gallery has a lower
rail with wider pale piers spaced among thinner frames. The parameters in
`authors/round_hall.json` approximate visible ratios, not field dimensions.
The window assembly stays inside its map outline and existing reveals.
No photo pixels, silhouettes, collision, vegetation, paving or lighting
change. The glazed model does not imply a remodeled lake-facing facade.

Build the same fixture with `--with-round-hall --with-plaza-paving
--with-teach1-south --with-west-booth --with-teach1-west --with-teach2-south`;
capture `nmwai` with the existing 1.0.26 framing for side-by-side review.

### M1 South Gate fixed eye: Qiu Shi south-facing bays

The previously used South Gate view shows larger grouped classroom bays
and a separate narrow-post gallery in shadow under the roof. The
`south_openings` recipe in `authors/teach1_south.json` scopes the paired
classroom windows and deeper gallery to the mapped south segment only.
Floor heights, roof outline, ground-floor windows and west face stay
registered. Widths are appearance estimates; no sign, doorway or east
return vents are inferred from the photograph. Capture the existing
`nmwai` camera with the same fixture flags as Round Hall.

### M1 South Gate fixed eye: pool-south longitudinal inlay

The center stripe running toward the exterior camera was a 0.18 m color
inlay on the stone field and cross-path of the same registered apron.
The fixed reference does not show that continuous broad stripe. Remove
the inlay from this author input only. Keep the original 8 mm slab
joints, the distinct warm transverse band, the pool coping and the same
terrain/collision surface. This does not restyle the inner plaza.

### Reproducible South Gate preview archive

This build keeps the W1 and P4 entries and adds South Gate / Round Hall /
Qiu Shi / Zhi Xing models to one contiguous terrain extent. The public play
entry for South Gate is derived from the published dry west-approach spawn,
not the private panorama camera. The basin is omitted from the terrain; the authored model owns the waterline. Other water does not enter the ground collider.

Use the Linux x86-64 Blender 4.3.2 hash enforced by the checkpoint builder,
the repo-pinned Python environment and runtime npm lock (Node 24.24.0), and
the unchanged world-v1.0.26 world.pack (the compile gate verifies its digest).
From the release-tag checkout, after installing dependencies as above:

```sh
PYTHON=python
BITS=/absolute/path/to/verified/world.pack
OUT=/absolute/path/to/new/build
"$PYTHON" world-three/tools/build_checkpoint.py --pack "$BITS" --out "$OUT/checkpoint"
"$PYTHON" world-three/tools/build_preview_release.py --source . --pack "$BITS" \
  --checkpoint "$OUT/checkpoint/static" --out "$OUT/stage" \
  --archive "$OUT/world-three-pilot.tar.gz"
sha256sum "$OUT/world-three-pilot.tar.gz"
```

Rerun in two empty directories and compare the gzip bytes. Only the
manifest-listed ground, chunks, GLBs and Basis decoders go into the archive.
The source lock in the StuDev pin is the branch commit written as
`ground_source`; the existing `source_commit` field still records map input.

The current StuDev stager admits exactly W1/P4 in `cameras`, so the named
South Gate location is additive in `preview_starts`. Existing players can
walk into the expanded extent; exposing the separate start, render-ground
finishes, trees and the authored blockers requires the runtime to consume
those fields. In the existing runtime the GLB mesh collider and the primary
ground support remain the fallback, not a certification of the authored
collision or the five M1 routes. P17 checks South Gate and library with the
same pinned build before any web cutover.

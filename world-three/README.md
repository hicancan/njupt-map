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

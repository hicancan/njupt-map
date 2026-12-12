# M0 lighting-only comparison

Freeze W1 at `W1-r3` and P4 at `P4-r2`. The next public-to-owner review
keeps the same camera, geometry, material parameters, ground, and planting
as these frames. Restore real vegetation in its own later round. Do not
compare a moved camera or count a new tree as a lighting gain.

P17 owns runtime sky, lighting, cascaded sun shadows, tone mapping and
atmosphere. Use the actual campus geolocation and a recorded local timestamp
with timezone; when capture time is unknown, label the chosen test time
rather than implying that it matches the reference recording. Document sun
elevation/azimuth, exposure and shadow settings. P14 owns deterministic
Cycles AO and indirect-light work, using original assets and no reference
pixels. Keep direct sun out of the indirect bake; avoid counting the same
indirect contribution in the runtime sky and in a bake. Do not fold the
result into the shared base-color textures.

Render the frozen scene with old lighting and revised lighting in the same
browser/backend. Test the bake off/on independently, under the same new
light. Save camera and source hashes, separate light settings, timing and
texture cost. Inspect the depth and direction of the W1 arcade shadow and
the separation of P4 eaves, soffits and facade layers before deciding what
to keep. Report the software browser as such; device performance remains
unmeasured. Publish the updated three-panel comparisons in the private
review/m0 directory. Keep only pure synthetic previews in this repository.

## Superseding cadence: two-view refinement

After the first daylight trial, run a 4–5 hour bounded refinement of W1 and
P4 only. Iterate on whichever visible difference is largest, not light
alone; don't wait for owner approval between rounds. Archive each paired
W1-pN/P4-pN in the private review directory with the change, exact camera and
input versions. The final images go to two fresh P17-controlled reviewers,
randomized against 1.0.26 for realism and willingness to enter. This is the
two-view check, not the four-reviewer M1 comparison. Actual device
performance belongs to Default's follow-up, not this refinement decision.

P17 daylight reference for p1: StuDev `a4ccadf`, 2026-09-15 at 15:15
China Standard Time, solar azimuth 247.91° and altitude 35.75°. ACES Filmic
and CSM were already on in the direct-light trial. The separate p1 Cycles
bake used provisional indirect-light parameters; don't claim it matches
this measured solar direction until rebuilt with matched inputs. The frozen
controls do not contain trees; additional authored planting is a separate
round. Do not transfer private photo pixels out of the review repository.

## Superseding workflow: short independently verifiable segments

The long task ended at p9. Resume from the private `review/m0/xhigh-resume`
pair and its immutable input hashes, or the fallback p3/p2 against the same
frozen context. Use Astra 6.3 xhigh directly for every modeling or judgment
step; high only for mechanical work. Do not use Persistent or Max. Each
segment makes one diagnostic or visual change, verifies the comparison,
pushes it, and records done / next / blockers in the appearance board.
Do not claim the whole replay is byte-identical: two matched bake assets
and four paired frame renders matched, but the clean whole-replay bundle
check still needs re-running. The unvalidated scratch script is not shipped.

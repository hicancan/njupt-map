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

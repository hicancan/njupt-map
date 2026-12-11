# Twenty postcard camera positions

This is the exact ordered list of the postcard observations and the camera
handoff for verified entries. `postcard-camera-roster.json` does not replace
`views.json`, add a renderer dependency, or change the existing pose gate.

Two ground positions have passed independent geometric validation:
Wenyuan Road Junction and South Gate Outside. South Gate Outside is framed
toward the gate at source-relative **ath 180°, atv 0°**, 960×540 and 65°
vertical FOV. Its source preview visibly distinguishes the low name wall and
water from the higher drive-through canopy behind, with both building wings
in frame. The reference crop is reproduced with the existing
`src.world.review.camera.crop` and the same rotation used to compute the
engine camera. Source JPEGs and the crop remain private. Wenyuan Road keeps
its already reviewed framing. Numeric success does not certify the rendering.

Dingshan's aerial source now also has a complete camera and checked photo
frustum: 8 controls on three buildings fit, 10 controls on four other
buildings held out (0.87° median, 1.58° maximum, rank six). The image is
not assumed level; pitch and roll are solved. The private 960×540 reference
crop at relative ath 91°, atv 20°, VFOV 65° reproduces exactly and contains
foreground forest, campus roofs, and the distant skyline. The resection and
evidence live in `dingshan-postcard.json`; the older aerial and ground
consumer tables are unchanged. This is a camera sign-off, not a surveyed
absolute elevation or a blind appearance pass.

The other 17 remain pending as full postcard cameras. Record complete pose,
validated reference frustum and independent visual pass separately, and
only compare photos and renders from the same frustum. The appearance team
owns the unlabeled side-by-side review and release outputs.

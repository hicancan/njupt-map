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

The other 18 remain pending as full postcard cameras. In particular, the
Dingshan source is aerial and its earlier validated position/yaw did not
independently determine roll, pitch and postcard framing. The source's
default heading is not a substitute. Record complete pose, validated reference
frustum and independent visual pass separately, and only compare photos and
renders from the same frustum. The appearance team owns the unlabeled
side-by-side review and release outputs.

# Photo-matched diagnostics, not a new regression camera

Keep the original W1/P4 bindings unchanged. A candidate photo pose is in EUS
(east, up, south) meters and lists orthonormal right/up/forward axes plus
pinhole K and the exact reference pixel viewport. Keep the subject and the
rendered crop used in calibration fixed. Camera control picks, source image
hash, fitted landmarks and held-out reprojection errors belong in the
private review repository. Do not fit missing façade details as if they were
camera errors; flag ambiguous or poorly fitting poses as estimates.

For the photo match, both versions render at the same optical center. The
reference adapters use 1280×720 centered wide captures with zero roll,
then apply a pure ray-to-ray reprojection to the agreed lens, roll, and
principal point. This is independent of scene contents. It does not match
game pixels to the photograph. Coverage and basis checks fail closed; no
filled overscan or 2D stretch. The unmodified released 1.0.26 pack is
checked by SHA; temporary instrumentation freezes and logs only the review
camera. No player, model, asset, or production world change ships from this.
The same staging runs for Three using copied manifests. Do not commit real
reference imagery or a real-photo triptych to this repository.

Use each capture command's `--help`. For Three, pass the capture script
from the locally prepared matched-daylight harness (expects `--bake on`).
Both use local Playwright and Chromium software WebGL2, only to obtain the
still. Then assemble the agreed reference and the two rectified images with
`reference_board.py`; it refuses different panel sizes. Bake versus direct
ground shadows is a separate diagnostic. Do not use these photos to replace
the old performance or regression protocol.

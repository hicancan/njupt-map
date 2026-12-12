import numpy as np
import pytest
from PIL import Image

from reference_camera import basis, centered_lens, legacy_pose, optical_pose, rectify


def profile(roll=0, angle=65):
    r = basis(.7, -.2)
    c, s = np.cos(roll), np.sin(roll)
    rr = r @ [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    return dict(eye_eus=[21.5, -13.03, 12.5], right_eus=rr[:, 0], up_eus=-rr[:, 1],
                forward_eus=rr[:, 2], viewport=[200, 110], K=centered_lens(200, 110, angle))


def test_identity_and_world_basis():
    p = profile()
    im = Image.fromarray(np.arange(22000, dtype=np.uint16).astype(np.uint8).reshape(110, 200))
    dst = rectify(im, p, .7, -.2, 65)
    assert im.tobytes() == dst.tobytes()
    pose = legacy_pose(p)
    assert pose["xyz"] == pytest.approx([21, -14.5, -13])
    assert pose["pitch_rad"] == pytest.approx(-.2)
    assert pose["yaw_rad"] == pytest.approx(.7)


def test_rolled_target_must_be_inside_source():
    p = profile(.15)
    im = Image.new("RGB", (200, 110), "grey")
    assert rectify(im, p, .7, -.2, 90).getpixel((199, 109)) == (128, 128, 128)
    with pytest.raises(ValueError, match="does not cover"):
        rectify(im, p, .7, -.2, 55)


def test_rejects_reflection():
    p = profile()
    p["right_eus"] = -p["right_eus"]
    with pytest.raises(ValueError, match="invalid calibrated camera"):
        optical_pose(p)

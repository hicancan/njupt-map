"""Capture the real browser at the independently checked south gate exterior pose."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.world.review.camera import face_ray, recipe, sha
from src.world.review.capture import capture

SCENE = "xl_gro_nmwai"
# Freeze the near-centre of the arc in the source image before opening renders.
# Express picks on the 650x650 inspection view; face_ray centres the same ray.
FOCUS = face_ray("b", 515.5, 281.5, 650)


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("binding", "control", "cube", "www", "pack", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--chrome", required=True)
    a = parser.parse_args()
    b = json.loads(a.binding.read_bytes())["scenes"][SCENE]
    controls = json.loads(a.control.read_bytes())
    assert controls["scene"] == SCENE and sha(a.control) == b["input_sha256"]
    expected = controls["face_sha256"]
    assert set(expected) == set("frbl")
    for side, digest in expected.items():
        assert sha(a.cube / (side + ".png")) == digest, side
    frustum = recipe(SCENE, b, *FOCUS, width=960, height=540, vfov=25)
    # The surveyed photo was taken lower than a normal adult eye above the
    # paved ground. A shorter temporary camera carrier keeps its feet out of
    # the collision volume; the optical centre/readback stays at the binding.
    frustum["probe_eye_height"] = .75
    with TemporaryDirectory() as tmp:
        # The common comparison reader accepts square faces by this suffix;
        # use lossless source bytes without encoding or altering the archive.
        faces = Path(tmp)
        for side in "frblud":
            (faces / (side + ".jpg")).symlink_to((a.cube / (side + ".png")).resolve())
        result = capture(a.www, a.pack, frustum, a.out, a.chrome, faces, b["input_sha256"])
    print(json.dumps(dict(pack_sha256=result["pack_sha256"],
                          frame=result["game_sha256"], comparison=str(a.out / "comparison.png"),
                          marker_error_px=[p["residual_px"] for p in result["pins"]])))


if __name__ == "__main__":
    main()

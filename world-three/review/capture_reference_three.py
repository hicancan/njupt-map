"""Capture a reference-pose diagnostic from a prepared static Three stage.

Uses an isolated stage copy, not the shipping manifest. Both engines
can use the same rectifier to remove differences of lens and roll.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

from reference_camera import legacy_pose, optical_pose, rectify

SIZE = [1280, 720]


def capture(harness, stage, profile, camera, out, chromium, fov):
    eye, basis, _ = optical_pose(profile)
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        copied = Path(tmp) / "stage"
        shutil.copytree(stage, copied)
        file = copied / "manifest.json"
        manifest = json.loads(file.read_bytes())
        base = manifest["cameras"][camera]
        if base["id"] != camera:
            raise ValueError("expected pinned W1 or P4 camera manifest")
        pose = {**base, "position": eye.tolist(), "target": (eye+basis[:, 2]).tolist(),
                "viewport": SIZE, "vfov": fov, "crop": [0, 0, *SIZE]}
        manifest["cameras"][camera] = pose
        file.write_text(json.dumps(manifest, sort_keys=True, allow_nan=False) + "\n")
        png = out / "wide.png"
        subprocess.run([sys.executable, str(harness), str(copied), "--camera", camera,
                        "--out", str(png), "--chromium", str(chromium), "--backend", "webgl2",
                        "--software", "--bake", "on"], check=True, env={**os.environ,
                            "WORLD_LIGHT_LOOK": "daylight", "WORLD_LIGHT_AO": "off"})
        record = json.loads(png.with_suffix(".json").read_bytes())
        if record["pose"] != pose:
            raise ValueError("different pose captured")
        yawpitch = legacy_pose(profile)
        with Image.open(png) as frame:
            rectify(frame.convert("RGB"), profile, yawpitch["yaw_rad"],
                    yawpitch["pitch_rad"], fov).save(out / "rectified.png")
        (out / "reference-profile.json").write_text(json.dumps(profile, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("harness", "stage", "profile", "out", "chromium"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--camera", choices=["W1", "P4"], required=True)
    p.add_argument("--fov", type=float, default=88.0)
    q = p.parse_args()
    capture(q.harness, q.stage, json.loads(q.profile.read_bytes()), q.camera,
            q.out, q.chromium, q.fov)

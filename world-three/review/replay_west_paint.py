"""Apply only the west mural to the calibrated, unpainted stair checkpoint.

python world-three/review/replay_west_paint.py --pack <1.0.26/world.pack> \
    --stage <replay_west_stair output> --runtime <p11 runtime with npm ci> \
    --out build/world-three/stage
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "truth"))
from compile import Scene, save, verify_inputs
from riser_paint import bind_risers

BARE = "413d4eb542848009c2a9d456784deceb500b9cac8b78aebbc63d53df401853af"
VIEW = "fb357854123769a4146b145703bcbf1d21f8b8bab4653b510a0556a9fa7fd70a"


def replay(pack, stage, runtime, out):
    verify_inputs()
    scene = Scene(pack)
    meta = json.loads((stage / "manifest.json").read_bytes())
    file = Path("truth/context.json")
    raw = (stage / file).read_bytes()
    if (meta["context"] != {"file": file.as_posix(), "sha256": BARE}
            or hashlib.sha256(raw).hexdigest() != BARE
            or hashlib.sha256((stage / "view.js").read_bytes()).hexdigest() != VIEW):
        raise ValueError("expected the calibrated unpainted west stair")
    data = json.loads(raw)
    bind_risers(data, scene.entries, scene.seat)
    if not data.get("riser_paint") or {k: v for k, v in data.items() if k != "riser_paint"} != json.loads(raw):
        raise ValueError("unexpected surface change")
    with tempfile.TemporaryDirectory() as tmp:
        src, bundle = Path(tmp) / "world-three/runtime", Path(tmp) / "bundle"
        (Path(tmp) / "twin/vocabulary").mkdir(parents=True)
        palette = Path("twin/vocabulary/materials.json")
        shutil.copyfile(ROOT.parent / palette, Path(tmp) / palette)
        shutil.copytree(runtime, src, ignore=shutil.ignore_patterns("node_modules"))
        (src / "node_modules").symlink_to((runtime / "node_modules").resolve(), target_is_directory=True)
        build = ["node", src / "build.mjs", bundle]
        subprocess.run(build, check=True)
        if hashlib.sha256((bundle / "view.js").read_bytes()).hexdigest() != VIEW:
            raise ValueError("wrong viewer or changed lighting")
        for patch in ("context.js", "riser-paint.js"):
            shutil.copyfile(ROOT / "runtime" / patch, src / patch)
        subprocess.run(build, check=True)
        shutil.copytree(stage, out)
        shutil.copyfile(bundle / "view.js", out / "view.js")
    save(out / file, data)
    meta["context"]["sha256"] = hashlib.sha256((out / file).read_bytes()).hexdigest()
    (out / "manifest.json").write_bytes((json.dumps(meta, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("pack", "stage", "runtime", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    replay(**vars(p.parse_args()))

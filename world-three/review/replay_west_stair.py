"""Reproduce the west-stair A/B on the exact frozen p11 terrain.

Run: python world-three/review/replay_west_stair.py --pack <1.0.26/world.pack>
     --stage <p11 static directory> --out build/world-three/stairs
No stage content other than the terrain and its manifest hash is regenerated.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "truth"))
from compile import Scene, SITES, save, verify_inputs
from context import Mesh, proxies, region
from entries import install

P11 = "076c6d53afaca91ab72f11e6a6530b934fde0ffe95c5adadaf4c3b78066dedaa"


def replay(pack, stage, out):
    verify_inputs()
    scene = Scene(pack)
    meta = json.loads((stage / "manifest.json").read_bytes())
    file = Path("truth/context.json")
    raw = (stage / file).read_bytes()
    if (meta["context"] != {"file": file.as_posix(), "sha256": P11}
            or hashlib.sha256(raw).hexdigest() != P11):
        raise ValueError("expected the frozen p11 ground")
    data = json.loads(raw)
    # The archived fixture predates per-material ground counts. Rebuild only
    # the proxy suffix and verify every vertex before assigning the boundary.
    mesh = Mesh()
    if proxies(scene, region([scene.spec(s) for s in SITES]), mesh) != data["proxies"]:
        raise ValueError("different background hosts")
    points = list(mesh.positions)
    xyz = data["positions_enu"]
    for g in data["groups"]:
        ids = mesh.groups[g["id"]]
        if ids:
            old = [tuple(xyz[3*i:3*i+3]) for i in g["indices"][-len(ids):]]
            if old != [points[i] for i in ids]:
                raise ValueError("different proxy geometry")
        g["ground_triangles"] = (len(g["indices"]) - len(ids)) // 3
    if sum(g["ground_triangles"] for g in data["groups"]) != data["ground_triangles"]:
        raise ValueError("different ground triangle count")
    for entry in scene.entries:
        install(data, entry, scene.seat(entry.owner), scene.materials[entry.material])
    shutil.copytree(stage, out)
    save(out / file, data)
    meta["context"]["sha256"] = hashlib.sha256((out / file).read_bytes()).hexdigest()
    (out / "manifest.json").write_bytes((json.dumps(meta, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("pack", "stage", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    replay(**vars(p.parse_args()))

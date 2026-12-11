"""Compare an additive canopy underside against its exact released world pack."""
import argparse
import hashlib
import json
from pathlib import Path

from audit_basin import CAMPUS, unpack


def audit(before, after):
    a, b = map(unpack, (before, after))
    index = CAMPUS + "landmarks.json"
    old, new = (json.loads(pack[index]) for pack in (a,b))
    original, appended = new["subjects"][:-1], new["subjects"][-1]
    assert old["subjects"] == original
    assert appended["subject"] == "soffit/仙林/南门/高门廊"
    assert {k:v for k,v in old.items() if k != "subjects"} == {
        k:v for k,v in new.items() if k != "subjects"}
    assert not a.keys()-b.keys()
    assert {k for k in a.keys() if a[k] != b[k]} == {index}
    added_models = {CAMPUS + "models/" + part["model"] + ".obj" for part in appended["parts"]}
    assert b.keys()-a.keys() == added_models | {CAMPUS + "textures/" + appended["texture"]}
    prior_solids = {tuple(p) for p in (*old["solid"], *old["covered"], *(q[0] for q in old["shaped"]))}
    assert not prior_solids & {tuple(part["pos"]) for part in appended["parts"]}
    points = [round(float(line.split()[2])+part["pos"][1], 4)
              for part in appended["parts"]
              for line in b[CAMPUS + "models/" + part["model"] + ".obj"].decode("ascii").splitlines()
              if line.startswith("v ")]
    assert min(points) == -5.72 and max(points) == -5.475
    return {
        "before_sha256": hashlib.sha256(before.read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(after.read_bytes()).hexdigest(),
        "bytes": after.stat().st_size,
        "delta_bytes": after.stat().st_size-before.stat().st_size,
        "original_attachments_byte_identical": len(original),
        "append_models": len(added_models),
        "append_triangles": sum(p["triangles"] for p in appended["parts"]),
        "append_vertices_local_y_m": [min(points), max(points)],
        "raster_collisions_spawn_and_routes_unchanged": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2))

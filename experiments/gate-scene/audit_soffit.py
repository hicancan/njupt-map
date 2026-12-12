"""Compare an additive canopy underside against its exact released world pack."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import zstandard
from shapely import coverage_union_all
from shapely.geometry import Polygon, box

from src.world.format import ARRAYS
from audit_basin import CAMPUS, unpack


def packed_bearing(pack):
    header = json.loads(pack[CAMPUS + "campus.json"])
    data = zstandard.ZstdDecompressor().decompress(pack[CAMPUS + "campus.bin"])
    x0, z0, w, h = [header[k] for k in ("x0", "z0", "w", "h")]
    planes, offset = {}, 0
    for name, _, dtype in ARRAYS:
        a = np.frombuffer(data, dtype=dtype, count=w*h, offset=offset).reshape(h,w)
        planes[name], offset = a, offset+a.nbytes
    owner = header["building_ids"].index("仙林/圆楼")
    lo, hi = -5, -4
    mask = (planes["building"] == owner) & (planes["base"] <= lo) & (hi <= planes["top"])
    z, x = np.nonzero(mask)
    return coverage_union_all([box(i+x0-.5, j+z0-.5, i+x0+.5, j+z0+.5)
                               for i,j in zip(x,z, strict=True)]).buffer(.0002)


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
    support = packed_bearing(b)
    witness_y, triangles = [], 0
    for part in appended["parts"]:
        px,py,pz = part["pos"]
        obj = b[CAMPUS + "models/" + part["model"] + ".obj"].decode("ascii").splitlines()
        xyz = []
        for line in obj:
            if line.startswith("v "):
                x,y,z = [float(v) for v in line.split()[1:]]
                xyz.append((px-x, pz+z))
                witness_y.append(round(py+y, 4))
            if line.startswith("f "):
                points = [xyz[int(point.split("/")[0])-1] for point in line.split()[1:]]
                footprint = Polygon(points).convex_hull
                assert support.covers(footprint), (part["model"], points)
                triangles += 1
    assert min(witness_y) == -5.72 and max(witness_y) == -5.475
    assert triangles == sum(p["triangles"] for p in appended["parts"])
    return {
        "before_sha256": hashlib.sha256(before.read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(after.read_bytes()).hexdigest(),
        "bytes": after.stat().st_size,
        "delta_bytes": after.stat().st_size-before.stat().st_size,
        "original_attachments_byte_identical": len(original),
        "append_models": len(added_models),
        "append_triangles": triangles,
        "triangles_with_actual_packed_roof_bearing": triangles,
        "append_vertices_local_y_m": [min(witness_y), max(witness_y)],
        "raster_collisions_spawn_and_routes_unchanged": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2))

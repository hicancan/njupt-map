"""Prove the new room and its boxes leave the released south approach intact."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import zstandard
from shapely import union_all
from shapely.geometry import LineString, box

from src.world.format import ARRAYS, MISSING
from audit_basin import CAMPUS, unpack


def audit(before, after):
    a,b = map(unpack,(before,after))
    index = CAMPUS+"landmarks.json"
    assert not a.keys()-b.keys()
    assert {p for p in a.keys() if a[p]!=b[p]} == {index}
    old,new = [json.loads(p[index]) for p in (a,b)]
    assert new["solid"] == old["solid"] and new["covered"] == old["covered"]
    assert new["subjects"][:-1] == old["subjects"]
    assert new["shaped"][:len(old["shaped"])] == old["shaped"]
    added = new["subjects"][-1]
    assert added["subject"] == "gatehouse/仙林/南门/西门房"
    assert b.keys()-a.keys() == {CAMPUS+"textures/"+added["texture"],
                                *(CAMPUS+"models/"+p["model"]+".obj" for p in added["parts"])}

    header = json.loads(b[CAMPUS+"campus.json"])
    w,h,x0,z0 = [header[k] for k in ("w","h","x0","z0")]
    raw = zstandard.ZstdDecompressor().decompress(b[CAMPUS+"campus.bin"])
    planes, offset = {}, 0
    for name,_,dtype in ARRAYS:
        row = np.frombuffer(raw,dtype,count=w*h,offset=offset).reshape(h,w)
        planes[name],offset = row,offset+row.nbytes
    caps = {(x,z) for x,z,*_ in json.loads(b[CAMPUS+"finished.json"])["columns"]}
    old_nodes = {tuple(p) for p in old["solid"]+old["covered"]}
    old_nodes.update(tuple(p) for p,_ in old["shaped"])
    old_nodes.update(tuple(p["pos"]) for s in old["subjects"] for p in s["parts"])
    patches, tops, horizontal = [], set(), set()
    new_boxes = new["shaped"][len(old["shaped"]):]
    for (x,y,z), boxes in new_boxes:
        j,i = z-z0,x-x0
        assert (x,y,z) not in old_nodes and (x,z) not in caps
        assert planes["building"][j,i] == 0 and planes["water"][j,i] == MISSING and planes["ground"][j,i] == -17
        for xlo,ylo,zlo,xhi,yhi,zhi in boxes:
            assert all(-.5 <= l < u <= .5 for l,u in ((xlo,xhi),(ylo,yhi),(zlo,zhi)))
            if xhi-xlo > 1e-4 and zhi-zlo > 1e-4:
                patches.append(box(x+xlo,z+zlo,x+xhi,z+zhi))
            tops.add(round(y+yhi,4))
        horizontal.add((x,z))
    region = union_all(patches)
    track_file = CAMPUS.replace("campus/","campus_life/")+"tracks.json"
    distances = {r["way"]:LineString(r["xz"]).distance(region)
                 for r in json.loads(b[track_file])["tracks"]}
    assert min(distances.values()) > 6
    corridors = {x:LineString(((x,-829),(x,-690))).distance(region) for x in (48,49)}
    assert min(corridors.values()) > 6
    assert -12.18 in tops and -11.88 in tops # roof deck and rim are distinct physical elevations
    return dict(before_sha256=hashlib.sha256(before.read_bytes()).hexdigest(),
                after_sha256=hashlib.sha256(after.read_bytes()).hexdigest(),
                bytes=after.stat().st_size,delta_bytes=after.stat().st_size-before.stat().st_size,
                new_touched_voxels=len(new_boxes), horizontal_bearing_cells=len(horizontal),
                actual_collidable_plan_m2=round(region.area,3), safe_w_m=corridors,
                minimum_actor_track_m=round(min(distances.values()),3),
                mesh_triangles=sum(p["triangles"] for p in added["parts"]),
                unchanged_spawn_surface_and_existing_boxes=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())),indent=2))

"""Pin west-booth material changes to the exact released positions and collisions."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from audit_basin import CAMPUS, unpack


def obj(raw):
    data = {k:[] for k in ("v","vt","vn","g","f")}
    for line in raw.decode("ascii").splitlines():
        kind,*values = line.split()
        if kind == "f":
            entry = [[int(x)-1 for x in v.split("/")] for v in values]
        elif kind == "g":
            entry = values[0]
        else:
            entry = tuple(map(float,values))
        data[kind].append(entry)
    return data


def audit(before, after):
    a,b = map(unpack,(before,after))
    index = CAMPUS+"landmarks.json"
    old,new = (json.loads(p[index]) for p in (a,b))
    select = lambda rows:next(s for s in rows["subjects"] if s["subject"]=="gatehouse/仙林/南门/西门房")
    original,updated = select(old),select(new)
    assert a.keys()-b.keys() == {CAMPUS+"textures/"+original["texture"]}
    assert not b.keys()-a.keys()
    assert old["shaped"]==new["shaped"] and old["solid"]==new["solid"] and old["covered"]==new["covered"]
    assert [s for s in old["subjects"] if s!=original]==[s for s in new["subjects"] if s!=updated]
    assert [{k:v for k,v in p.items() if k!="tiles"} for p in updated["parts"]]==original["parts"]
    models = [CAMPUS+"models/"+p["model"]+".obj" for p in updated["parts"]]
    assert {p for p in a.keys()&b.keys() if a[p]!=b[p]} == {*models,index,CAMPUS+"landmarks.lua"}
    materials = json.loads(a[CAMPUS+"materials.json"])["materials"]
    max_error,faces,edge_checks = 0.,0,0
    for path,part in zip(models,updated["parts"],strict=True):
        l,r = obj(a[path]),obj(b[path])
        assert l["v"] == r["v"]
        assert [[v[0] for v in f] for f in l["f"]]==[[v[0] for v in f] for f in r["f"]]
        assert len(r["f"]) == part["triangles"]
        want = [materials[k]["texture"] + ("^[noalpha" if materials[k]["kind"]=="glass" else "")
                for k in r["g"]]
        assert want == part["tiles"] and 1 <= len(want) <= 6
        assert all(CAMPUS+"textures/"+k.split("^",1)[0] in a for k in want)
        for tri in r["f"]:
            assert len({v[2] for v in tri}) == 1
            assert abs(math.hypot(*r["vn"][tri[0][2]])-1.) < 2e-6
            for (vi,ui,_),(vj,uj,_) in zip(tri,tri[1:]+tri[:1],strict=True):
                error = abs(math.dist(r["vt"][ui],r["vt"][uj])-math.dist(r["v"][vi],r["v"][vj]))
                max_error = max(max_error,error)
                edge_checks += 1
            faces += 1
    assert max_error < .0002  # 1 m of surface is 1 repeat of the existing 64px world tile
    return dict(before_sha256=hashlib.sha256(before.read_bytes()).hexdigest(),
                after_sha256=hashlib.sha256(after.read_bytes()).hexdigest(),
                bytes=after.stat().st_size,delta_bytes=after.stat().st_size-before.stat().st_size,
                fixed_anchor_count=len(models), unchanged_triangles=faces, checked_uv_edges=edge_checks,
                maximum_uv_metric_error_m=max_error, new_texture_images=0,
                unchanged_collision_spawn_terrain_and_actors=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))

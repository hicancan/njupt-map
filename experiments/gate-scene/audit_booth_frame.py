"""Check the rendered west-booth frame against the exact unchanged public approaches."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path

from audit_basin import CAMPUS, unpack
from audit_booth_finish import obj

KEY = "gatehouse/仙林/南门/西门房"
NEW_TILE = "paint-dusty-blue"


def audit(before, after):
    a,b = map(unpack,(before,after))
    lm,mat = (CAMPUS+f for f in ("landmarks.json","materials.json"))
    old,new = (json.loads(p[lm]) for p in (a,b))
    m0,m1 = (json.loads(p[mat]) for p in (a,b))
    blue = m1["materials"].pop(NEW_TILE)
    assert m0 == m1
    tile = CAMPUS+"textures/"+blue["texture"]
    assert tile not in a and tile in b

    subject_set = lambda m:[s["subject"] for s in m["subjects"]]
    assert subject_set(old) == subject_set(new)
    # IDs are dense in the authoring compiler; compare reindexed entries by
    # stable subject and local part records, not string suffixes on the model.
    models = set()
    model = lambda p:CAMPUS+"models/"+p["model"]+".obj"
    for left,right in zip(old["subjects"],new["subjects"],strict=True):
        pairs = (left["parts"],right["parts"])
        models.update(model(p) for parts in pairs for p in parts)
        if left["subject"] == KEY:
            original,framed = pairs
            continue
        assert {k:v for k,v in left.items() if k!="parts"} == {k:v for k,v in right.items() if k!="parts"}
        for p,q in zip(*pairs,strict=True):
            assert {k:v for k,v in p.items() if k!="model"} == {k:v for k,v in q.items() if k!="model"}
            assert a[model(p)] == b[model(q)], left["subject"]
    assert {k:v for k,v in a.items() if k not in {*models,lm,mat}} == {
            k:v for k,v in b.items() if k not in {*models,lm,mat,tile}}
    assert old["schema"] == new["schema"] and old["solid"] == new["solid"] and old["covered"] == new["covered"]

    xyz = lambda m:{tuple(node):shapes for node,shapes in m["shaped"]}
    x0,x1 = map(xyz,(old,new))
    xy = lambda boxes:{(x,z) for x,y,z in boxes}
    assert xy(x0) == xy(x1)  # unchanged ground contact coverage, including parcels and roads
    changed = {node for node in x0.keys()|x1.keys() if x0.get(node)!=x1.get(node)}
    assert changed and all(31<=x<=42 and -16<=y<=-12 and -815<=z<=-807 for x,y,z in changed)
    assert all(abs(x-48)>=6 and abs(x-49)>=6 for x,_,_ in changed)

    material_set = m1["materials"]|{NEW_TILE:blue}
    triangles = Counter()
    err = 0.
    for part in framed:
        m = obj(b[model(part)])
        assert 1 <= len(m["g"]) <= 6
        assert part["tiles"] == [
            material_set[k]["texture"] + ("^[noalpha" if material_set[k]["kind"]=="glass" else "")
            for k in m["g"]]
        assert len(m["f"]) == part["triangles"]
        for tri in m["f"]:
            assert len({p[2] for p in tri}) == 1
            assert abs(math.hypot(*m["vn"][tri[0][2]])-1.) < 2e-6
            for (vi,ui,_),(vj,uj,_) in zip(tri,tri[1:]+tri[:1],strict=True):
                err=max(err,abs(math.dist(m["vt"][ui],m["vt"][uj])-math.dist(m["v"][vi],m["v"][vj])))
        triangles.update(m["g"])
    assert set(triangles) == {"tile-white","stone-dark-grey","glass-blue","paint-dusty-blue","alu-grey"}
    assert err < .0002
    return {
        "before_sha256":sha256(before.read_bytes()).hexdigest(),
        "after_sha256":sha256(after.read_bytes()).hexdigest(),
        "bytes":after.stat().st_size,"delta_bytes":after.stat().st_size-before.stat().st_size,
        "triangles":[sum(p["triangles"] for p in each) for each in (original,framed)],
        "changed_local_collision_nodes":len(changed),
        "total_shape_boxes":[sum(map(len,level.values())) for level in (x0,x1)],
        "max_boxes_per_node":[max(map(len,level.values())) for level in (x0,x1)],
        "maximum_uv_metric_error_m":err,
        "pack_columns_spawn_paths_and_all_other_subject_geometry_unchanged":True,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))

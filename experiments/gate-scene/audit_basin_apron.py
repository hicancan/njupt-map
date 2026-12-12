"""Audit the one visual apron against the exact released dry playing surface."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from shapely import union_all
from shapely.geometry import Polygon, box
import zstandard

from audit_basin import CAMPUS, unpack
from audit_booth_finish import obj
from src.world.format import ARRAYS, MISSING


def audit(before,after):
    a,b = map(unpack,(before,after))
    index = CAMPUS+"landmarks.json"
    l,r = (json.loads(pack[index]) for pack in (a,b))
    assert l["subjects"] == r["subjects"][:-1]
    assert {k:v for k,v in l.items() if k!="subjects"} == {
        k:v for k,v in r.items() if k!="subjects"}
    new = r["subjects"][-1]
    assert new["subject"] == "apron/仙林/南门/水池南侧石坪"
    models = [CAMPUS+"models/"+p["model"]+".obj" for p in new["parts"]]
    assert not a.keys()-b.keys() and b.keys()-a.keys()==set(models)
    assert {k for k in a if a[k]!=b[k]}=={index}
    assert all(tuple(p["pos"]) not in
               {tuple(v) for v in l["solid"]+l["covered"]} | {tuple(q[0]) for q in l["shaped"]}
               for p in new["parts"])

    head=json.loads(b[CAMPUS+"campus.json"])
    w,h,x0,z0=[head[k] for k in ("w","h","x0","z0")]
    raw=zstandard.ZstdDecompressor().decompress(b[CAMPUS+"campus.bin"])
    planes,offset={},0
    for name,_,dtype in ARRAYS:
        values=np.frombuffer(raw,dtype,count=w*h,offset=offset).reshape(h,w)
        planes[name],offset=values,offset+values.nbytes
    caps={(x,z) for x,z,*_ in json.loads(b[CAMPUS+"finished.json"])["columns"]}
    eligible,wet=[],[]
    for x in range(43,74):
        for z in range(-836,-819):
            j,i=z-z0,x-x0
            cell=box(x-.5,z-.5,x+.5,z+.5)
            if planes["water"][j,i]!=MISSING:
                wet.append(cell)
            if (planes["ground"][j,i]==-17 and planes["water"][j,i]==MISSING
                and planes["building"][j,i]==0 and planes["surf"][j,i]==0 and (x,z) not in caps):
                eligible.append(cell)
    support=union_all(eligible)
    polys=[]
    for model,part in zip(models,new["parts"],strict=True):
        x,y,z=part["pos"]
        mesh=obj(b[model])
        verts=[(x-e,z+n) for e,_,n in mesh["v"]]
        assert all(abs(u+y+16.492)<1e-5 for _,u,_ in mesh["v"])
        assert len(mesh["f"])==part["triangles"]
        assert all(tile in ("campus_mat_paving_grey.png","campus_mat_paving_warm_stone.png")
                   for tile in part["tiles"])
        polys.extend(Polygon([verts[i] for i,_,_ in f]) for f in mesh["f"])
    visible=union_all(polys)
    assert support.buffer(.0002).covers(visible)
    assert visible.intersection(union_all(wet).buffer(-.0002)).area<.00001
    assert 60 < visible.area < 120
    assert visible.distance(union_all(wet)) < .08
    return dict(before_sha256=hashlib.sha256(before.read_bytes()).hexdigest(),
                after_sha256=hashlib.sha256(after.read_bytes()).hexdigest(),
                bytes=after.stat().st_size,delta_bytes=after.stat().st_size-before.stat().st_size,
                area_square_m=visible.area,actual_grass_cells_covered=sum(c.intersection(visible).area>.00025
                                         for c in eligible),
                render_top_m=-16.492,existing_collision_top_m=-16.5,
                triangles=len(polys),render_anchors=len(models),new_texture_images=0,
                unchanged_water_roads_walls_spawn_terrain_and_collision=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))

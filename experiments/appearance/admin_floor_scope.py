"""Read-only figure/footprint intake for the Administration south facade."""
import argparse
from hashlib import sha256
import io
from itertools import pairwise
import json
import math
from pathlib import Path
import tarfile

import numpy as np
from shapely.geometry import LineString, Point, shape
from shapely.geometry.polygon import orient
import zstandard

from src.map.authored import ROOT,load_layers,project_local
from src.map.storey_levels import storey_layout
from src.world.format import ARRAYS

OWNER="仙林/行政楼"
FORM=f"form/{OWNER}/南翼主体"
PACK="22193c7541836703acdfa859202fc48d644a40eeea787d2ece6bfb916d42a79c"
MOD="luanti/games/njupt/mods/campus/"


def parse(path):
    blob=path.read_bytes()
    digest=sha256(blob).hexdigest()
    if digest!=PACK:
        raise ValueError(f"expected exact v1.0.19, saw {digest}")
    names={MOD+x for x in ("campus.bin","campus.json","facades.json")}
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(blob)) as stream:
        with tarfile.open(fileobj=stream,mode="r|") as tar:
            data={f.name:tar.extractfile(f).read() for f in tar if f.name in names}
    h=json.loads(data[MOD+"campus.json"])
    raw=zstandard.ZstdDecompressor().decompress(data[MOD+"campus.bin"])
    dims=(h["h"],h["w"]); size=math.prod(dims)
    off=0; cells={}
    for name,_,dtype in ARRAYS:
        cells[name]=np.frombuffer(raw,dtype,size,off).reshape(dims)
        off+=cells[name].nbytes
    if off!=len(raw):
        raise ValueError("world column size mismatch")
    return digest,h,cells,json.loads(data[MOD+"facades.json"])["plans"]


def source_readback(root, pack, aerial=None):
    digest,h,cells,profiles=parse(pack)
    baseline=load_layers(root,names=("buildings","building_forms","entrances"))
    f=next(q for q in baseline["buildings"] if q["properties"]["id"]==OWNER)
    row=f["properties"]
    k=h["building_ids"].index(OWNER)
    profile=json.loads((root/"twin/buildings/行政楼.json").read_bytes())
    south=next(q for q in baseline["building_forms"] if q["properties"]["id"]==FORM)
    local=lambda g:project_local(shape(g),h["origin_easting_northing"])
    poly=orient(local(south["geometry"]))
    # Source polygons are ENU; physical south is the outward normal, never the
    # image's left/right and never another form with the same owner.
    banks=[]
    for a,b in pairwise(poly.exterior.coords):
        dx,dn=b[0]-a[0],b[1]-a[1]; size=math.hypot(dx,dn)
        if size<7 or -dx/size>-.96:
            continue
        banks.append({"start_m":[round(q,3) for q in a],"end_m":[round(q,3) for q in b],
                      "length_m":round(size,3),"outward_EN":[round(dn/size,4),round(-dx/size,4)]})
    union = [(x+.5,z+.5) for x in range(math.floor(poly.bounds[0]),math.ceil(poly.bounds[2]))
             for z in range(math.floor(poly.bounds[1]),math.ceil(poly.bounds[3])) if poly.covers(Point(x+.5,z+.5))]
    xy=lambda x,z:(math.floor(z)-h["z0"],math.floor(x)-h["x0"])
    owned=sum(int(cells["building"][xy(x,z)]==k) for x,z in union)
    levels=storey_layout(row["levels"],row["height_m"],authored=row.get("storey_heights_m"),
                         profile=profile.get("storeys"))
    entry={q["properties"]["id"]:list(local(q["geometry"]).coords[0])
           for q in baseline["entrances"] if q["properties"]["parent"]==OWNER}
    cameras={"outside_south_diagnostic":[-146,-15.03,-928],"west_court_diagnostic":[-158,-15.03,-853]}
    for x,y,z in cameras.values():
        j,i=xy(x,z)
        if cells["building"][j,i] or cells["water"][j,i]!=-32768 or cells["ground"][j,i]!=-17:
            raise ValueError("diagnostic game pose is no longer above a dry free column")
    result={"world_pack_sha256":digest,"owner":OWNER,"owner_index":k,"owner_cells":int((cells["building"]==k).sum()),
            "source_form":FORM,"south_form_owned_cells":int(owned),"south_banks":banks,
            "same_owner_forms":[q["properties"]["id"] for q in baseline["building_forms"] if q["properties"]["building"]==OWNER],
            "doors_stay":{q:[round(v,3) for v in item] for q,item in entry.items()},
            "baseline_storey_ranges_relative_m":[[round(z,3),round(z+t,3)] for z,t in levels],
            "baseline_game_fallback":[{"bay_m":p.get("bay"),"pier_m":p.get("post"),"runs":len(p["runs"]),
                                       "range_m":p["range"],"glass":p.get("glass")} for p in profiles if p["id"]==k],
            "diagnostic_game_eyes_ENU_world_order_xyz":cameras}
    edges=[LineString([s["start_m"],s["end_m"]]) for s in banks]
    result["door_count_on_south_banks"]=sum(min(Point(q).distance(e) for e in edges)<=1.5 for q in entry.values())
    if aerial:
        src=json.loads(aerial.read_bytes())["scenes"]
        result["orientation_sanity_aerial_estimates"]={}
        c=poly.centroid
        for n in ("xl_air_jxlq","xl_air_nanmen"):
            e,north=src[n]["xy_m"]
            result["orientation_sanity_aerial_estimates"][n]={"observer_EN":[e,north],
                "north_of_south_wing_m":round(north-c.y,3),
                "bearing_to_south_wing_center_deg":round(math.degrees(math.atan2(c.x-e,c.y-north)),2),
                "can_see_unobstructed_south_facing_plane":north<min(a["start_m"][1] for a in banks)}
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pack",type=Path)
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--aerial",type=Path)
    a=p.parse_args()
    print(json.dumps(source_readback(a.root,a.pack,a.aerial),indent=2,ensure_ascii=False))

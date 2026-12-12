"""Take only witnessed stone on the landward side of the Wenyuan ball row."""
import argparse
import json
from pathlib import Path
from runpy import run_path

import numpy as np
from shapely import set_precision, union_all
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import transform

from src.map.authored import M_TO_WGS, load_layers, origin_of, project_local

ID = "仙林/surfaces/041"
# Visible spherical bollards at nine independent stations of the same physical
# row. These are image picks on xl_air_nanmen/d normalized to 1000px, not a
# proposed arrangement of spheres, lane paint or a new camera registration.
PICKS = ((850,470),(851,491),(855,515),(860,536),(865,560),(868,587),
         (872,612),(876,638),(879,666))
PHOTO_SHA256 = "4827ce2782fd91a90099c5bbea503054e3e41259171695055704a2c4ba22db17"


def edge(root):
    matrix = run_path(str(root/"experiments/appearance/wenyuan-apron.py"))["UV_TO_EN"]
    observed = np.column_stack((PICKS,np.ones(len(PICKS))))@matrix
    slope,intercept = np.polyfit(*observed.T,1)
    x0,x1 = float(observed[:,0].min()),float(observed[:,0].max())
    y0,y1 = x0*slope+intercept,x1*slope+intercept
    residual = max(abs(observed[:,1]-(slope*observed[:,0]+intercept)))
    if not (.34<slope<.43 and 33<x1-x0<39 and residual<.8):
        raise ValueError("unrecognizable bollard row; recheck the original view")
    # The inside corner is tiled. Immediately outside the row is an asphalt
    # shoulder in the ground photo, even where the old game displays grass.
    return Polygon(((x0,y0),(x1,y1),(x1,y1+2.6),(x0,y0+2.6))), observed


def continuation(root):
    land,_ = edge(root)
    layers = load_layers(root,names=("campuses","waters","greens","buildings","sports","surfaces","ways"))
    origin = origin_of(layers)
    local = lambda f:project_local(shape(f["geometry"]),origin)
    styles = json.loads((root/"twin/landscape/ground.json").read_bytes())["ways"]
    exclusions = []
    for name in ("waters","greens","buildings","sports","surfaces","ways"):
        for feature in layers[name]:
            prop = feature["properties"]
            if not feature["geometry"] or prop["id"]==ID:
                continue
            host = local(feature)
            if name=="ways":
                spec=styles.get(prop["kind"])
                if not spec:
                    continue
                width=spec["width_m"]/2
                if host.distance(land)>width:
                    continue
                host=host.buffer(width,cap_style="flat")
            if host.intersects(land):
                exclusions.append(host)
    added=land.difference(union_all(exclusions))
    if not 1 < added.area < 20:
        raise ValueError(f"expected only tiny stone-edge gaps, got {added.area:.3f} m²")
    geom=set_precision(transform(lambda x,y,z=None:M_TO_WGS(x+origin[0],y+origin[1]),added),1e-7)
    def coords(x):
        return [coords(a) for a in x] if isinstance(x,(tuple,list)) else round(x,7)
    data=mapping(geom)
    return {"type":"Feature","properties":{"id":ID,"name":"文苑路口近侧步道石坪收边"},
            "geometry":{"type":data["type"],"coordinates":coords(data["coordinates"])}}


def update(root):
    file=root/"map/layers/surfaces.geojson"
    doc=json.loads(file.read_bytes())
    doc["features"]=sorted([p for p in doc["features"] if p["properties"]["id"]!=ID]+[continuation(root)],
                           key=lambda p:p["properties"]["id"])
    file.write_text(json.dumps(doc,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n",
                    encoding="utf8",newline="\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path.cwd())
    update(p.parse_args().root)

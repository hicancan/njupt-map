"""Trace the northern plaza side, without repainting roadway or planted islands."""
import argparse
import json
from pathlib import Path
from shapely import set_precision, union_all
from shapely.geometry import LineString, Polygon, box, mapping, shape
from shapely.ops import transform
from src.map.authored import M_TO_WGS, load_layers, origin_of, project_local

SURFACE="仙林/surfaces/038"

def apron(root):
    layers=load_layers(root,names=("campuses","surfaces","greens","waters","buildings"))
    o=origin_of(layers)
    local=lambda f:project_local(shape(f["geometry"]),o)
    greens={f["properties"]["id"]:local(f) for f in layers["greens"]}
    def vertices(ident):
        poly=greens[ident].simplify(.2)
        pts=list(poly.exterior.coords)[:-1]
        minx,minz,maxx,maxz=poly.bounds
        ref=[(maxx,maxz),(maxx,minz),(minx,maxz),(minx,minz)]
        return [min(pts,key=lambda p:sum((a-b)**2 for a,b in zip(p,c))) for c in ref]
    ne,se,_,_=vertices("仙林/greens/021")
    _,_,nw,sw=vertices("仙林/greens/022")
    field=Polygon((ne,nw,sw,se))
    # A clipped patch of the stone plaza pictured behind the near kerb. The
    # separate vehicular shoulder, adjacent road profiles, and beds are not edited.
    protected=[LineString((ne,se)).buffer(2.4,cap_style="square"),
               LineString((nw,sw)).buffer(2.4,cap_style="square")]
    protected.extend(local(f).buffer(.18) for name in ("waters","greens","buildings")
                     for f in layers[name] if f["geometry"] and local(f).intersects(field))
    # Keep the earlier witnessed islands at their original survey boundary.
    protected.extend(local(f).buffer(.91) for f in layers["surfaces"]
                     if f["properties"]["id"]=="仙林/surfaces/036" and f["geometry"] and local(f).intersects(field))
    candidate=field.intersection(box(25,-899,93,-871)).difference(union_all(protected))
    if candidate.geom_type not in {"Polygon","MultiPolygon"} or not 285 < candidate.area < 520:
        raise ValueError(f"unrecognized near plaza boundary: {candidate.geom_type} {candidate.area:.3f}")
    snap=set_precision(transform(lambda x,y,z=None:M_TO_WGS(x+o[0],y+o[1]),candidate),1e-7)
    def round_coordinates(v):
        return [round_coordinates(a) for a in v] if isinstance(v,(tuple,list)) else round(v,7)
    m=mapping(snap)
    return {"type":"Feature","geometry":{"type":m["type"],"coordinates":round_coordinates(m["coordinates"])},
            "properties":{"id":SURFACE,"name":"南门车行口北侧灰石铺地"}}

def update(root):
    p=root/"map/layers/surfaces.geojson"; data=json.loads(p.read_bytes())
    data["features"]=sorted([f for f in data["features"] if f["properties"]["id"]!=SURFACE]+[apron(root)],
                            key=lambda f:f["properties"]["id"])
    p.write_text(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n",
                 encoding="utf-8",newline="\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--update",action="store_true")
    a=p.parse_args()
    if a.update:update(a.root)
    else:print(json.dumps(apron(a.root),ensure_ascii=False))

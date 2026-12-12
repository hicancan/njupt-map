"""Trace the known inner half of the Admin west forecourt, in authored metres."""
import argparse
import json
from pathlib import Path

from shapely import set_precision, union_all
from shapely.geometry import box, mapping, shape
from shapely.ops import transform

from src.map.authored import M_TO_WGS, load_layers, origin_of, project_local

OWNER = "仙林/行政楼"
SURFACE = "仙林/surfaces/037"
CAMERA_XZ = (-158, -853)


def court(root):
    layers = load_layers(root, names=("campuses", "building_forms", "ways", "waters", "greens"))
    origin = origin_of(layers)
    local = lambda f: project_local(shape(f["geometry"]), origin)
    forms = {f["properties"]["id"].rsplit("/",1)[-1]: local(f)
             for f in layers["building_forms"] if f["properties"]["building"] == OWNER}
    # Limit the new paint to the visible inner forecourt. Its outer limit is
    # the end of the north-south approach before the distinct bend to the hall.
    arrival = next(f for f in layers["ways"] if f["properties"]["id"] == "仙林/way/0900")
    west = tuple(local(arrival).coords)[-2][0]
    left, right, hall = forms["454"], forms["南翼主体"], forms["连体门厅"]
    hull = box(west+0.25, right.bounds[3], hall.bounds[0]+1.05, left.bounds[1])
    exclusions = union_all([left.buffer(.15), right.buffer(.15), hall.buffer(.15),
                            *[local(f) for name in ("waters","greens") for f in layers[name]]])
    want = hull.difference(exclusions)
    if want.geom_type != "Polygon" or not 300 < want.area < 410:
        raise ValueError("Admin court trace no longer matches the bounded interior geometry")
    coordinates = mapping(set_precision(transform(lambda x,y,z=None:
                                  M_TO_WGS(x+origin[0],y+origin[1]),want),1e-7))["coordinates"]
    coords = [[[round(x,7),round(y,7)] for x,y in ring] for ring in coordinates]
    return {"geometry":{"coordinates":coords,"type":"Polygon"},
            "properties":{"id":SURFACE,"name":"行政楼西庭院铺装"},"type":"Feature"}


def update(root):
    path = Path(root)/"map/layers/surfaces.geojson"
    doc = json.loads(path.read_bytes())
    doc["features"] = sorted(
        [f for f in doc["features"] if f["properties"]["id"] != SURFACE] + [court(root)],
        key=lambda f:f["properties"]["id"])
    path.write_text(json.dumps(doc,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n",
                    encoding="utf-8",newline="\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--update",action="store_true")
    a=p.parse_args()
    if a.update:
        update(a.root)
    else:
        print(json.dumps(court(a.root),ensure_ascii=False))

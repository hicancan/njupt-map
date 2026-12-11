"""Reproduce the administrative exterior revision from the pre-P14 authored map.

Use an untouched 04185342 checkout as input; emits just the seven Admin features.
Independent official ground and air views constrain features, not centimetres.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from pyproj import Transformer
from shapely import set_precision
from shapely.geometry import MultiPolygon, Polygon, box, mapping, shape
from shapely.ops import transform

from src.map.authored import load_layers, origin_of, project_local


def rebuild(root):
    layers = load_layers(root, names=("campuses", "buildings", "building_forms"))
    o = origin_of(layers)
    owner = "仙林/行政楼"
    donor = {f["properties"]["id"]: f for f in layers["building_forms"]
             if f["properties"]["building"] == owner}
    local = lambda f: project_local(shape(f["geometry"]), o)
    shell = local(donor["form/仙林/行政楼/454"])
    nx, ny, east, north = shell.bounds
    admin = local(next(f for f in layers["buildings"] if f["properties"]["id"] == owner))
    south = min(admin.geoms, key=lambda p: p.centroid.y)
    # The eastern curved end is in the inherited northern authored outline.
    # Partition the footprint; do not infer curvature from cropped panorama pixels.
    annex = shell.intersection(box(-70.6, ny-1, east+1, -827.9))
    # Existing protrusion points toward the southern axis. Fill only its short
    # residual to that wing; not a new exterior site or route. Width/levels
    # here are visual estimates, not an assertion of surveyed walls/doors.
    shoulder = shell.intersection(box(-140.8, ny-1, -117.7, -845.15))
    bridge = shoulder.union(box(-138.75, -863.20, -119.25, ny+1.45))
    main = shell.difference(shoulder).difference(annex)
    q = Transformer.from_crs(32650, 4326, always_xy=True)
    def wgs(e, n, z=None):
        return q.transform(e+o[0], n+o[1])
    def form(key, p, bottom, top, colour):
        snapped = set_precision(transform(wgs, p), 1e-7, mode="valid_output")
        def rounded(a):
            return tuple(rounded(b) for b in a) if isinstance(a, (list, tuple)) else round(a, 7)
        g = mapping(snapped)
        geometry = {**g, "coordinates": rounded(g["coordinates"])}
        stored = shape(geometry)
        if not (isinstance(stored, (Polygon, MultiPolygon)) and stored.is_valid and stored.area > 0):
            raise ValueError(f"invalid stored form after stable precision snap: {key}")
        return {"geometry": geometry,
                "properties": {"base": bottom, "building": owner, "color": colour,
                               "id": "form/"+owner+"/"+key, "top": top}, "type": "Feature"}
    # Keep mapped high north rates, lower the courtyard transverse hall and
    # two-storey rounded end rather than stretching north wall to their roofs.
    c = "#D4D7D6"; top = "#E6E7E7"
    # Main halls use observed approximate relative heights; only the inherited
    # main top holds the pre-existing author 22.3 m datum.
    rows = [form("454",main,0.0,21.9,c), form("455",main,21.9,22.3,top),
            form("南翼主体",south,0.0,20.5,c),form("南翼屋面",south,20.5,21.0,top),
            form("圆角报告厅",annex,0.0,8.0,c),form("圆角报告厅屋面",annex,8.0,8.45,top),
            form("连体门厅",bridge,0.0,11.75,c)]
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("--update", type=Path, help="candidate checkout; replace the Admin forms only")
    a = p.parse_args()
    new = rebuild(a.reference)
    if a.update is None:
        print(json.dumps(new, ensure_ascii=False))
    else:
        path = a.update / "map/layers/building_forms.geojson"
        data = json.loads(path.read_bytes())
        owner = "仙林/行政楼"
        data["features"] = [f for f in data["features"] if f["properties"]["building"] != owner] + new
        data["features"].sort(key=lambda f: f["properties"]["id"])
        path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))+"\n")

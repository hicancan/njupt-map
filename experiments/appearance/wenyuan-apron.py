"""Derive witnessed South Gate paving fields (no photo necessary at build time)."""
import json
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.polygon import orient
from shapely.validation import explain_validity
from shapely.ops import transform, unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import M_TO_WGS, load_layers, origin_of, project_local  # noqa: E402

# Ground-plane fit to the pool and flag lawn, in pixel centres of the normalized
# 1000 px xl_air_nanmen d face. RMS on independent verge corners 1.53 m.
UV_TO_EN = np.array([
    [0.04066309921972051, -0.1990428879945855],
    [-0.18669088825767807, -0.037316102878443995],
    [131.52999736915334, -691.4444860421092],
])
# Inscribed observations of slab fields, not edges or curb measurements. In
# the rotated source image north is to the left, east is toward the top.
FIELDS = {
    "仙林/surfaces/035": ("南门水池两侧铺装", (
        ((416, 569), (454, 567), (565, 582), (601, 587), (587, 610), (433, 603)),
        ((414, 418), (443, 427), (590, 441), (612, 448), (606, 470), (573, 463), (436, 447)),
    )),
    "仙林/surfaces/036": ("文苑路口内侧铺装", (
        ((616, 438), (824, 480), (835, 495), (623, 462)),
        ((589, 591), (815, 625), (831, 655), (596, 621)),
        ((831, 538), (854, 545), (870, 634), (846, 645)),
    )),
}


def apron(root=ROOT):
    layers = load_layers(root, names=("campuses", "greens", "waters", "sports", "buildings",
                                    "building_forms", "surfaces", "ways"))
    origin = origin_of(layers)
    if origin != [681692.108, 3554893.117]:
        raise ValueError("ground calibration belongs to the original authored origin")

    def local(f):
        return project_local(shape(f["geometry"]), origin)

    fields = {sid: unary_union([Polygon(np.column_stack((xy, np.ones(len(xy)))) @ UV_TO_EN)
                                for xy in polygons])
              for sid, (_, polygons) in FIELDS.items()}
    extent = unary_union(list(fields.values())).envelope
    protected = []
    # Never replace a real wet/green/solid/sports surface. The narrow setbacks
    # are evidence limits, not inferred physical kerbs or grade constraints.
    for name in ("greens", "waters", "sports", "buildings", "building_forms", "surfaces"):
        for f in layers[name]:
            if not f["geometry"] or f["properties"]["id"] in FIELDS:
                continue
            g = local(f)
            if g.distance(extent) < 1:
                protected.append(g.buffer(.75))
    rules = json.loads((root / "twin/landscape/ground.json").read_bytes())["ways"]
    for f in layers["ways"]:
        r = rules.get(f["properties"]["kind"])
        if not f["geometry"] or not r or r["material"] != "asphalt":
            continue
        line = local(f)
        half = r["width_m"] / 2
        if line.distance(extent) < half + 1:
            protected.append(line.buffer(half + .75, cap_style="flat", join_style="mitre"))
    mask = local(layers["campuses"][0]).difference(unary_union(protected))

    def lon_lat(x, y):
        return M_TO_WGS(np.asarray(x) + origin[0], np.asarray(y) + origin[1])

    for sid, field in fields.items():
        region = field.intersection(mask).buffer(-.10, join_style="mitre")
        parts = [p for p in getattr(region, "geoms", (region,)) if p.geom_type == "Polygon"
                 and p.area >= 5]
        if not parts:
            raise ValueError(f"{sid}: no witnessed clear ground remains")
        # Seven decimal WGS84 is the precision of the rest of the authored layer.
        def ring(line):
            points = []
            for x, y in line.coords:
                p = [round(x, 7), round(y, 7)]
                if not points or p != points[-1]:
                    points.append(p)
            return points

        # Keep deterministic ordering across geometry-batch implementations.
        parts.sort(key=lambda p: (round(p.centroid.x, 4), round(p.centroid.y, 4)))
        coords = []
        for p in parts:
            geo = orient(transform(lon_lat, p.simplify(.08, preserve_topology=True)), sign=1)
            coords.append([ring(geo.exterior), *(ring(r) for r in geo.interiors)])
        result = {"type": "MultiPolygon", "coordinates": coords}
        if not shape(result).is_valid:
            raise ValueError(f"{sid}: unstable round-trip geometry {explain_validity(shape(result))}")
        yield {"type": "Feature", "properties": {"id": sid, "name": FIELDS[sid][0]},
               "geometry": result}


if __name__ == "__main__":
    print(json.dumps(list(apron()), ensure_ascii=False, sort_keys=True, separators=(",", ":")))

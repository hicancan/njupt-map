"""Read the *emitted* eager mesh against all authored water footprints in the site clip.

Uses wet triangle XY and per-vertex Z, not the input triangulation. Measurements
are against authored geometry/levels, not a survey or a contemporary gauge.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from shapely import STRtree, union_all
from shapely.geometry import Polygon, shape
from surface_roles import surface_role

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from src.twin.pack import load_pack, read_packed_section


def audit(pack):
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    site = project_local(shape(layers["campuses"][0]["geometry"]), origin).buffer(250)
    controls = json.loads((ROOT / "map/layers/terrain.geojson").read_bytes())["features"]
    datum, = [f["properties"]["height_m"] for f in controls if f["properties"]["kind"] == "datum"]
    levels = {f["properties"]["water"]: f["properties"]["water_level_m"] - datum for f in controls
              if f["properties"]["kind"] == "water-level"}
    bodies = {}
    for f in layers["waters"]:
        water = project_local(shape(f["geometry"]), origin).intersection(site)
        if water.area > 0:
            bodies[f["properties"]["id"]] = water
    source = list(bodies.values())
    keys = list(bodies)
    candidates = STRtree(source)
    m, blob = load_pack(pack)
    meshes, verts, indices, instances = read_packed_section(blob, m['eager'])
    wet = {k: [] for k in keys}
    z_errors = {k: [] for k in keys}
    dry = []
    for x, y, z, _, _, _, _, mesh, _, _, flags, _ in instances:
        if surface_role(flags,m) != "visual":  # separate non-rendered ground support
            continue
        off, nv, fi, ni, scale, material, _ = meshes[mesh - m['palette']['count']]
        xyz = verts["p"][off:off + nv] * scale + [x, y, z]
        is_wet = m["materials"][material]["id"] == "water"
        for ix in indices[fi:fi + ni].reshape(-1, 3):
            pts = xyz[ix]
            poly = Polygon(pts[:, :2])
            if poly.area < 1e-9:
                continue
            if is_wet:
                i = candidates.nearest(poly.representative_point())
                key = keys[i]
                if not poly.buffer(.4).intersects(source[i]):
                    raise ValueError(f"{key}: water face outside reference area")
                wet[key].append(poly)
                z_errors[key].append(float(np.max(np.abs(pts[:, 2] - levels[key]))))
            else:
                dry.append(poly)
    dry_tree = STRtree(dry)
    output = []
    for key in keys:
        area = union_all(wet[key])
        ref = bodies[key]
        # Measure positive-area dry overlap on the wet interior (ignores a
        # 2 cm quantization band around its boundary). Missing wet faces
        # cannot pass silently: each footprint also has an IoU check.
        interior = area.buffer(-.02)
        overlap = sum(interior.intersection(dry[i]).area for i in dry_tree.query(interior, predicate="intersects"))
        iou = area.intersection(ref).area / area.union(ref).area
        row = {"id": key, "triangles": len(wet[key]), "author_visible_m2": round(ref.area, 3),
               "author_iou": round(iou, 6), "max_level_error_m": round(max(z_errors[key]), 6),
               "dry_overlap_m2": round(overlap, 7)}
        if iou < .97 or row["max_level_error_m"] > .02 or overlap > .001:
            raise ValueError(row)
        output.append(row)
    return {"registered": len(layers['waters']), "visible": len(keys),
            "scope": "all source waters inside the standard campus+250 m clip", "bodies": output}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pack", type=Path)
    print(json.dumps(audit(p.parse_args().pack), ensure_ascii=False, indent=2))

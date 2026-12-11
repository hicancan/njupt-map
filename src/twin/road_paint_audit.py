"""Check observed crosswalk paint in actual Twinview mesh payloads, not the palette."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from shapely import STRtree, union_all
from shapely.geometry import Polygon, box, shape
from twinview_compile.pack import COARSE, PHYSICAL_SUPPORT_ONLY, load_pack, read_packed_section

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.road_markings import ROAD_PAINT_MATERIAL
from src.world.facilities import observed_crossings


def _projected_faces(pack, roi, requested):
    doc, data = load_pack(pack)
    sections = [doc["eager"], *(s for s in doc["chunks"]
                 if "ground" in s["content"] and roi.intersects(box(*s["bounds"])))]
    by_id = {m["id"]: i for i, m in enumerate(doc["materials"])}
    wanted = {by_id[k]: k for k in requested if k in by_id}
    out = {k: [] for k in requested}
    for section in sections:
        tables, vertices, indices, instances = read_packed_section(data, section)
        for x, y, z, rx, ry, rz, rw, mesh_id, _, __, flags, ___ in instances:
            i = mesh_id - doc["palette"]["count"]
            if i < 0 or flags & (COARSE | PHYSICAL_SUPPORT_ONLY):
                continue  # ordinary terrain and its non-instanced linework only
            first, count, start, length, step, mid, _ = tables[i]
            if mid not in wanted:
                continue
            if (rx, ry, rz, rw) != (0, 0, 0, 32767):
                raise ValueError("expected world-oriented road surface faces")
            verts = vertices["p"][first:first+count].astype(float) * step + (x, y, z)
            lo, hi = verts.min(axis=0), verts.max(axis=0)
            if not roi.intersects(box(*lo[:2], *hi[:2])):
                continue
            for tri in verts[indices[start:start+length].reshape(-1, 3)]:
                poly = Polygon(tri[:, :2])
                if poly.area > 1e-8 and roi.intersects(poly):
                    out[wanted[mid]].append((poly, tri))
    return out


def _top(rows, points):
    tree = STRtree([p for p, _ in rows])
    reported = []
    for point in points:
        levels = []
        for i in tree.query(point, predicate="intersects"):
            a, b, c = rows[i][1]
            vec = np.linalg.solve(np.column_stack(((b-a)[:2], (c-a)[:2])),
                                  (point.x-a[0], point.y-a[1]))
            levels.append(float(a[2] + vec @ np.array((b[2]-a[2], c[2]-a[2]))))
        reported.append(max(levels, default=None))
    return reported


def audit(root, candidate, baseline=None):
    layers = load_layers(root, names=("campuses", "places"))
    origin = origin_of(layers)
    places = {f["properties"]["id"]: project_local(shape(f["geometry"]), origin)
              for f in layers["places"] if f["geometry"] and f["geometry"]["type"] == "Point"}
    recipe = json.loads((root / "twin/landscape/road-markings.json").read_bytes())
    stripes = list(observed_crossings(recipe, places))
    if not stripes:
        raise ValueError("no authored crossing stations")
    centres = [g.centroid for g in stripes]
    corridor = union_all(stripes)
    rows = _projected_faces(candidate, corridor.envelope.buffer(.1), (ROAD_PAINT_MATERIAL, "asphalt"))
    painted = rows[ROAD_PAINT_MATERIAL]
    paint_level = _top(painted, centres)
    ground = _top(rows["asphalt"], centres)
    old_ground = (None if baseline is None else
                  _top(_projected_faces(baseline, corridor.envelope.buffer(.1), ("asphalt",))["asphalt"], centres))
    off = [float(p-g) for p,g in zip(paint_level, ground, strict=True) if p is not None and g is not None]
    support_delta = ([] if old_ground is None else
                     [abs(o-g) for o,g in zip(old_ground, ground, strict=True) if o is not None and g is not None])
    # Check stray geometry only around this crosswalk; the material may later serve other sites.
    nearby = corridor.buffer(.35)
    allowed = corridor.buffer(.035)  # allow the scene's decoded XY lattice
    overspray = float(sum(poly.intersection(nearby).difference(allowed).area for poly,_ in painted))
    return {
        "passed": (len(off) == len(stripes) and all(-.005 <= v <= .035 for v in off) and overspray < .01
                   and (baseline is None or (len(support_delta) == len(stripes)
                                              and max(support_delta, default=0) <= .004))),
        "material_id": ROAD_PAINT_MATERIAL,
        "paint_faces_near_crossing": len(painted),
        "expected_centres": len(stripes),
        "painted_centres": sum(p is not None for p in paint_level),
        "asphalt_centres": sum(p is not None for p in ground),
        "paint_height_m": [min(off), max(off)] if off else None,
        "near_stripe_overspray_m2": overspray,
        "max_asphalt_replay_delta_m": max(support_delta) if support_delta else None,
        "scope": "decoded visual faces; not physical Walk or photographic acceptance",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path, help="build/twin directory with pack and manifest")
    p.add_argument("--baseline", type=Path, help="unchanged Twin pack directory")
    a = p.parse_args()
    report = audit(ROOT, a.candidate, a.baseline)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()

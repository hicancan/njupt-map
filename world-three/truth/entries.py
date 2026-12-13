"""Conform the Three terrain to the same authored section used by the map.

An entry replaces its entire support domain. Its sides and risers are rendered
at the end of their group, never in the prefix of upward walking triangles.
"""
from dataclasses import replace
import json
from math import isclose

import numpy as np
import shapely as sh
from shapely.geometry import Point, Polygon
from twinview_compile.entry_transitions import resolve

from src.map.authored import ROOT


def resolve_entries(scene):
    """Resolve only the transitions referenced by checkpoint hosts."""
    refs = {}
    for owner in sorted(set(scene.hosts.values())):
        record = json.loads((ROOT / "twin/buildings" / (owner.split("/", 1)[1] + ".json")).read_bytes())
        ref = record.get("terraced_atrium", {}).get("entry_transition")
        if ref:
            refs[ref] = owner
    rows = json.loads((ROOT / "map/terrain-grade.json").read_bytes())["entry_transitions"]
    requested = [r for r in rows if r["id"] in refs]
    ids = {f for r in requested for f in [r["threshold_form"], r["width_form"], *r["replace_forms"]]}
    registry = {p["id"]: (p["building"], scene.polygon(f)) for f in scene.layers["building_forms"]
                if (p := f["properties"])["id"] in ids}
    entries = resolve(requested, registry)
    if {k: v.owner for k, v in entries.items()} != refs:
        raise ValueError("missing or misbound checkpoint entrance")
    return tuple(entries.values())


def _clip(triangle, hole, tie, zone, base, blend):
    """Split a source facet at every boundary. Preserve the original outer seam."""
    p = Polygon(triangle[:, :2])
    if not p.intersects(zone):
        yield triangle
        return
    if p.area <= 1e-12:
        raise ValueError("expected a positive-area terrain facet")
    a, b, c = triangle
    nx, ny, nz = np.cross(b-a, c-a)

    def seat(x, y):
        h = a[2] - ((x-a[0])*nx + (y-a[1])*ny) / nz
        # Beyond the outer ring use the exact old plane; for the final half
        # metre of the approach and the soil under the cheeks, use host Z.
        if zone.contains(Point(x, y)):
            t = min(1., tie.distance(Point(x, y)) / blend)
            h = base + t*(h-base)
        return x, y, float(h)

    inside = p.intersection(zone)
    for patch in (p.difference(zone), inside.difference(tie), inside.intersection(tie).difference(hole)):
        for tri in sh.constrained_delaunay_triangles(patch).geoms:
            if tri.area > 1e-12:
                pts = list(tri.exterior.coords)[:3]
                if not tri.exterior.is_ccw:
                    pts.reverse()
                yield [seat(x, y) for x, y in pts]


def install(data, entry, base, material):
    """Locally replace terrain in a generated context, leaving assets and camera untouched."""
    # Existing map core defines the level approach immediately in front
    # of the toe. Carry that join around the sides to close the stair skirt.
    hole = entry.area
    width = entry.toe - entry.frame.bounds(entry.core)[0]
    tie = hole.buffer(width, join_style="mitre")
    zone = tie.buffer(entry.blend, join_style="mitre")
    sh.prepare(zone)
    if any(zone.covers(Point(*t["position_enu"][:2])) for t in data["trees"]):
        raise ValueError("a tree needs re-seating in the entry transition")
    source = np.array(data["positions_enu"]).reshape(-1, 3)
    groups = data["groups"]
    if not any(g["id"] == entry.material for g in groups):
        groups.append(dict(id=entry.material, color=material["base_color"], roughness=material["roughness"],
                           indices=[], ground_triangles=0))
    # Keep exact input vertices everywhere else. Weld arithmetic roundoff at
    # opposite traversals of a shared cut (1 nm, well below GPU precision).
    point_ids = {tuple(q): i for i, q in enumerate(source.round(9))}
    xyz = data["positions_enu"]

    def vertex(q):
        key = tuple(round(float(n), 9) for n in q)
        if key not in point_ids:
            point_ids[key] = len(xyz)//3
            xyz.extend(key)
        return point_ids[key]

    # Cosmetic nosings may not soften a step boundary: the pilot uses the
    # exact same tread tops for rendering and support, no second flat deck.
    shape = replace(entry, bevel=0.).pieces(base)
    pos, normals, _, _ = shape.arrays()
    walk = [vertex(q) for q, n in zip(pos, normals) if n[2] > 0]
    walls = [vertex(q) for q, n in zip(pos, normals) if n[2] == 0]
    if len(walk)+len(walls) != len(pos):
        raise ValueError("entry contains a downward face")
    removed = []
    for g in groups:
        end = g["ground_triangles"]*3
        old = np.array(g["indices"][:end], dtype=int).reshape(-1, 3)
        tris = source[old]
        lo, hi = np.array(zone.bounds).reshape(2, 2)
        hits = np.all((tris[:, :, :2].min(axis=1) <= hi)
                      & (tris[:, :, :2].max(axis=1) >= lo), axis=1)
        ids = []
        for i, face in enumerate(old):
            if not hits[i]:
                ids.extend(face.tolist())
                continue
            t = tris[i]
            removed.append(Polygon(t[:, :2]).intersection(hole))
            for triangle in _clip(t, hole, tie, zone, base, entry.blend):
                ids.extend(vertex(v) for v in triangle)
        if g["id"] == entry.material:
            ids.extend(walk)
        g["ground_triangles"] = len(ids)//3
        g["indices"] = ids + g["indices"][end:]
        if g["id"] == entry.material:
            g["indices"].extend(walls)
    if (not isclose(sum(p.area for p in removed), hole.area, abs_tol=1e-6)
            or hole.difference(sh.union_all(removed)).area > 1e-6):
        raise ValueError("entry does not replace exactly one complete support")
    data["ground_triangles"] = sum(g["ground_triangles"] for g in groups)

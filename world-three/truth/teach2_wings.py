"""Zhi Xing: visible outer wing finishes; no new footprints or route portals."""

import itertools
import json
from hashlib import sha256
from math import dist

from compile import ROOT, load_layers
from facade_mesh import patch, wall
from shapely.geometry import LineString, Point
from teach1_south import vent_band


def east_stairs(scene, layout):
    # Only this author needs cores. Do not add that source to unrelated stages.
    if sha256((ROOT / "map/layers/cores.geojson").read_bytes()).hexdigest() != layout["cores_sha256"]:
        raise ValueError("Zhi Xing stair source changed; recheck wing registration")
    records = load_layers(ROOT, names=("cores",))["cores"]
    cores = {
        f["properties"]["id"]: scene.polygon(f)
        for f in records
        if f["properties"]["kind"] == "stairs" and f["properties"]["id"] in layout["east_stairs"]
    }
    if set(cores) != set(layout["east_stairs"]):
        raise ValueError("Zhi Xing stair anchor missing")
    return cores


def _reveal(mesh, at, l, r, z, Z, depth, frame, *, stair=False):
    """Metered frame returns, split glazing and a clerestory in each classroom."""
    if r - l <= frame * 3 or Z - z <= frame * 3 or depth <= 0:
        raise ValueError("invalid teaching wing window")
    for h, reverse in ((z, False), (Z, True)):
        patch(
            mesh,
            "tile-warm-grey",
            [(*at(l), h), (*at(r), h), (*at(r, depth), h), (*at(l, depth), h)],
            [(l, 0), (r, 0), (r, depth), (l, depth)],
            reverse,
        )
    wall(mesh, "tile-white", at(l), at(l, depth), z, Z)
    wall(mesh, "tile-white", at(r, depth), at(r), z, Z)
    mid = (l + r) / 2
    cross = z + (Z - z) * (0.45 if stair else 0.74)

    def back(material, u, v, bottom, top):
        wall(mesh, material, at(u, depth), at(v, depth), bottom, top)

    back("alu-grey", l, r, cross - frame / 2, cross + frame / 2)
    for low, high in ((z, cross - frame / 2), (cross + frame / 2, Z)):
        pane = ("glass-block-grey" if stair else "glass-blue") if low == z else "glass-dark"
        back(pane, l, mid - frame / 2, low, high)
        back("tile-white" if stair else "alu-grey", mid - frame / 2, mid + frame / 2, low, high)
        back(pane, mid + frame / 2, r, low, high)


def _canopy(mesh, at, mid, seat, canopy):
    left, right = mid - canopy["w_m"] / 2, mid + canopy["w_m"] / 2
    depth = -canopy["d_m"]
    top = seat + canopy["h_m"]
    low = top - canopy["slab_m"]
    ring = [at(left, depth), at(right, depth), at(right), at(left)]
    # The back is the existing facade; no coplanar face against it.
    for i in (0, 1, 3):
        a, b = ring[i], ring[(i + 1) % 4]
        wall(mesh, canopy["slab"], a, b, low, top)
    for h, reverse in ((low, True), (top, False)):
        patch(mesh, "tile-warm-grey" if reverse else "roof-membrane", [(*p, h) for p in ring], ring, reverse)


def exterior(mesh, plan, centre, scene, heights, recipe, layout, plain_wall, *, east):
    """Replace only clear outer walls, rather than laying decals on a closed box."""
    result = {"classroom_bays": 0, "stair_bays": [], "end_screens": 0, "runs": 0}
    core_shapes = east_stairs(scene, layout) if east else {}
    materials = json.loads((ROOT / "twin/vocabulary/components.json").read_bytes())
    vent = materials["vent-grid"]
    (rule,) = recipe["facades"][3]["floors"]["all"]["A"]
    vent = {**vent["defaults"], **vent["materials"], **rule, "reveal_m": layout["vent_setback_m"]}
    (entry,) = (feature for feature in recipe["features"] if feature["c"] == "entrance-canopy")
    canopy = materials[entry["c"]]
    canopy = {**canopy["defaults"], **canopy["materials"], **entry}
    door = scene.polygon(scene.lookup("entrances", entry["entrance"]))
    coords = list(plan.exterior.coords)
    guides = heights[1:-1]
    for interior in plan.interiors:
        for a, b in itertools.pairwise(interior.coords):
            plain_wall(mesh, recipe["wall"], a, b, heights[0], heights[-1], guides)
    for a, b in itertools.pairwise(coords):
        width = dist(a, b)
        dx, dn = (b[0] - a[0]) / width, (b[1] - a[1]) / width

        def at(x, d=0, *, a=a, dx=dx, dn=dn):
            return a[0] + dx * x - dn * d, a[1] + dn * x + dx * d

        main = east and dn > 0.99 and min(a[0], b[0]) > plan.bounds[2] - 2
        spec = recipe["facades"][0 if main else 1]
        if main and layout["vent_end_min_m"] <= width < spec["where"]["min_length_m"]:
            for lo, hi in itertools.pairwise(heights):
                vent_band(mesh, at, 0, width, lo, hi, vent)
            result["end_screens"] += 1
            continue
        if width < spec["where"]["min_length_m"] or centre.distance(Point(at(width / 2))) < 0.01:
            plain_wall(mesh, recipe["wall"], a, b, heights[0], heights[-1], guides)
            continue
        result["runs"] += 1
        edge = LineString([a, b])
        margin = spec["margin_m"]
        count = round((width - 2 * margin) / spec["bay_m"])
        pitch = (width - 2 * margin) / count
        stairs = {}
        for key, area in core_shapes.items():
            if main and edge.distance(area) < 2:
                index = int((edge.project(area.centroid) - margin) / pitch)
                if index in stairs or not 0 <= index < count:
                    raise ValueError("ambiguous Zhi Xing staircase frontage")
                stairs[index] = key
                result["stair_bays"].append(key)

        portal = None
        if east and dx > 0.99 and edge.distance(door) < 1.5:
            portal = edge.project(door)
            if not canopy["w_m"] / 2 < portal < width - canopy["w_m"] / 2:
                raise ValueError("Zhi Xing west/east jambs do not fit the wall")
            _canopy(mesh, at, portal, heights[0], canopy)
            result["canopy"] = {
                "entrance": entry["entrance"],
                "centre_en": at(portal),
                "offset_m": edge.distance(door),
                "overhang_m": canopy["d_m"],
            }
        for level, (lo, hi) in enumerate(itertools.pairwise(heights), 1):
            family = "1" if level == 1 else "2-4" if level < 5 else "5-"
            (opening,) = spec["floors"][family]["A"]
            openings = []
            for i in range(count):
                mid = margin + pitch * (i + 0.5)
                stair = i in stairs
                span = min(layout["stair_slot_m"] if stair else opening["w_m"], pitch - spec["piers"]["w_m"])
                if level == 1 and portal is not None and abs(mid - portal) < (canopy["w_m"] + span) / 2:
                    continue
                openings.append((mid - span / 2, mid + span / 2, "stairs" if stair else "bay"))
            if level == 1 and portal is not None:
                half = canopy["w_m"] * 0.38
                openings.append((portal - half, portal + half, "porch"))
            cursor = 0.0
            for l, r, kind in sorted(openings):
                stair = kind == "stairs"
                z = lo + opening["sill_m"]
                Z = z + opening["h_m"]
                depth = spec["piers"]["depth_m"]
                if stair:
                    z, Z, depth = lo + 0.14, hi - 0.14, layout["stair_reveal_m"]
                elif kind == "porch":
                    z, Z, depth = lo, lo + canopy["h_m"] - canopy["slab_m"], layout["entry_reveal_m"]
                else:
                    result["classroom_bays"] += 1
                if not cursor < l < r < width or not lo <= z < Z < hi:
                    raise ValueError("Zhi Xing facade opening exceeds the mapped wall")
                wall(mesh, "tile-white", at(cursor), at(l), lo, hi)
                wall(mesh, recipe["wall"], at(l), at(r), lo, z)
                wall(mesh, "tile-white" if main else recipe["wall"], at(l), at(r), Z, hi)
                _reveal(mesh, at, l, r, z, Z, depth, layout["mullion_m"], stair=stair)
                cursor = r
            wall(mesh, "tile-white", at(cursor), b, lo, hi)
    if east and (
        sorted(core_shapes) != sorted(result["stair_bays"])
        or "canopy" not in result
        or result["end_screens"] != 1
    ):
        raise ValueError("expected two stair anchor bays, one end screen and one entrance")
    return result

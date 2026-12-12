"""Author/rule tree positions and original voxel crowns in campus column coordinates."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from itertools import groupby
import json
import math
from pathlib import Path

from shapely.geometry import shape
from twinview_compile.forecourt import layout as forecourt_layout
from twinview_compile.planting import plant
from twinview_compile.residence import yards
from twinview_compile.vegetation import vegetation_rows

from src.map.authored import project_local


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def candidates(root, layers, origin):
    """Use the same point precedence and clearance rules as the pinned twin compiler."""
    landscape = root / "twin/landscape"
    # These helpers project the very same authored geometry more than once.
    @lru_cache(maxsize=8192)
    def local(geometry):
        return project_local(geometry, origin)

    campus = local(shape(layers["campuses"][0]["geometry"]))
    spec, rules = (read(landscape / name) for name in ("planting.json", "ground.json"))
    authored = [(local(shape(f["geometry"])), f["properties"])
                for f in read(landscape / "trees.geojson")["features"]]
    ids = [p["id"] for _, p in authored]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate authored tree id")
    footprints = {f["properties"]["id"]: f for f in layers["buildings"]}
    gardens = []
    for file in sorted((root / "twin/buildings").glob("*.json")):
        record = read(file)
        if "courtyard_planting" in record:
            key = record["id"]
            gardens.append((key, local(shape(footprints[key]["geometry"])), record["courtyard_planting"]))
    _, beds = forecourt_layout(layers, local, read(landscape / "forecourts.json"), rules)
    residence = yards(layers, local, read(landscape / "residence-yards.json"))
    # A mapped point takes precedence over a generated row; a wood polygon does not.
    inventory_path = landscape / "vegetation.geojson"
    features = read(inventory_path)["features"] if inventory_path.is_file() else []
    point_rows, woods = ([f for f in features if (f["properties"]["kind"] == "wood") == wood]
                          for wood in (False, True))
    def mapped(features, prior):
        rows, report = vegetation_rows(features, layers, local, rules, spec, campus,
                                      fixed=[p for p, _ in prior])
        return [(pt, {**profile, "id": receipt["source"]["id"]}) for (pt, profile), receipt
                in zip(rows, report["placements"], strict=True)], report.get("attribution", [])

    # A clipped hedge is a row of low, solid foliage cells. It is not a tree
    # exclusion: adding the edging must not reshuffle even inferred trees.
    trees = [(p, f) for p, f in authored if not f.get("clipped_hedge")]
    hedges = [(p, f) for p, f in authored if f.get("clipped_hedge")]
    mapped_rows, attr = mapped(point_rows, trees)
    inferred = plant(layers, local, rules, spec, campus,
                     fixed=[p for p, _ in trees + mapped_rows], courtyards=gardens,
                     front_beds=beds, woodlands=read(landscape / "woodlands.json"), residence_beds=residence)
    woodland_rows, wood_attr = mapped(woods, trees + mapped_rows + inferred)
    return trees + mapped_rows + inferred + woodland_rows + hedges, attr or wood_attr


def crown_spans(form, height, diameter, seed):
    """Original metre-cell crown, with an actual stem and distinct species silhouettes.

    Each entry is [east, north, lowest, highest, slot] relative to the trunk ground
    node. Vertical ends are inclusive, slot 1 is bark, 2 is foliage.
    """
    if form not in {"round", "conical", "weeping"} or not (1 <= height <= 45 and 1 <= diameter <= 45):
        raise ValueError(f"unsupported tree: {form}/{height}/{diameter}")
    radius = diameter / 2
    reach = math.ceil(radius)
    low = min(height, max(2, round(height * (0.49 if form == "round" else 0.39))))
    spans = []
    for dz in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            distance = math.hypot(dx, dz)
            # Nonidentical outlines without runtime randomness (or changing the seat of a stem).
            angle = math.atan2(dz, dx)
            wobble = 1 + 0.07 * math.cos(3*angle + 2*seed) + 0.04 * math.sin(5*angle + seed)
            values = []
            for dy in range(1, height + 1):
                t = (dy - low + .5) / max(1, height - low + 1)
                width = 0.0
                if 0 < t < 1:
                    if form == "round":
                        width = radius * math.sqrt(max(0, 1-(2*t-1)**2))
                    elif form == "conical":
                        width = radius * (1-t)**.72
                    else:
                        width = radius * math.sqrt(max(0, 1-((t-.43)/.57)**2))
                leaf = (width > 0 and distance <= width*wobble) or (dx == dz == 0 and dy == height)
                if form == "weeping" and low-2 <= dy < low and dy >= 3:
                    leaf |= (.66*radius < distance <= .92*radius*wobble and (dx-dz+seed)%3 != 0)
                stem = dx == dz == 0 and (dy <= low or dy == 1)
                slot = 1 if stem else 2 if leaf else 0
                values.append(slot)
            start = 1
            for slot, same in groupby(values):
                end = start + sum(1 for _ in same) - 1
                if slot:
                    spans.append([dx, dz, start, end, slot])
                start = end + 1
    return spans


def write_vegetation(root, mod, layers, header, planes):
    """Generate an optional sparse layer, never modifying the underlying column planes."""
    candidates_, attr = candidates(Path(root), layers, tuple(header["origin_easting_northing"]))
    components = read(Path(root) / "twin/vocabulary/components.json")
    ground, water, surf, building = planes[:4]
    grass = {header["surfaces"].index(s) for s in ("grass", "green")}
    keys, templates, anchors, occupied = {}, [], [], set()
    sources, kept, blocked = Counter(), Counter(), []
    for point, props in candidates_:
        x, z = math.floor(point.x), math.floor(point.y)
        i, j = x-header["x0"], z-header["z0"]
        rule = props.get("rule", "authored")
        key = props.get("id", "")
        sources[rule] += 1
        reject = None
        if not (0 <= i < header["w"] and 0 <= j < header["h"]):
            reject = "outside_grid"
        elif building[j, i]:
            reject = "building"
        elif water[j, i] != -32768 or int(surf[j, i]) not in grass:
            reject = header["surfaces"][int(surf[j, i])]
        elif (x, z) in occupied:
            reject = "duplicate_cell"
        if reject:
            blocked.append([x, z, rule, key, reject])
            continue
        occupied.add((x, z))
        variant = "tree-" + props["species"] + ("-autumn" if props.get("autumn") else "")
        spec = components[variant]
        if spec["generator"] != "tree":
            raise ValueError(f"{variant} is not a tree component")
        profile = (variant, round(props["height_m"]), round(props["crown_m"]),
                   int(props.get("seed", 0)), bool(props.get("clipped_hedge")))
        if profile not in keys:
            _, height, diameter, seed, clipped = profile
            if clipped and (height, diameter) != (1, 1):
                raise ValueError(f"clipped hedge must occupy one foliage cell: {key}")
            spans = [[0, 0, 1, 1, 2]] if clipped else crown_spans(spec["defaults"]["form"], height, diameter, seed)
            keys[profile] = len(templates) + 1
            templates.append({"component": variant, "height": height, "diameter": diameter,
                              "reach": max(max(abs(dx),abs(dz)) for dx,dz,*_ in spans),
                              "materials": [spec["materials"][s] for s in ("trunk", "crown")], "spans": spans})
        anchors.append([x, int(ground[j,i]), z, keys[profile], rule, key])
        kept[rule] += 1
    output = {"version": 1, "templates": templates, "anchors": anchors, "clear_surfaces": sorted(grass),
              "attribution": attr, "candidates": dict(sorted(sources.items())), "kept": dict(sorted(kept.items())),
              "held": blocked}
    (Path(mod)/"vegetation.json").write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":"))+"\n",
                                             encoding="utf-8")
    return output

"""Apply real low treads through the same finished node boxes as physical grade."""

import json
from hashlib import sha256
from itertools import groupby
from math import ceil, floor, isclose

from shapely.geometry import Point

from src.map.authored import load_layers, project_local
from src.map.entry_steps import entry_steps
from .format import MISSING, SURFACES, read_planes
from .grade_seams import envelope, neighbours


def step_tops(s, ground, occupied, usable):
    """Rasterise only the named pad. Border stones are clipped to the surrounding grade.

    The exposed toe is the datum; the building floor may differ by an entire voxel
    at the wall. Repair at most a one-metre depression inside this apron. Do not
    extend an existing cliff laterally or cover a surface from a previous pass.
    """
    if not isclose(s.rise_m * 8, round(s.rise_m * 8)):
        raise ValueError(f"{s.entrance}: rise not representable in eighth metres")
    # Enumerate this one small apron, not the full world array for each door.
    x0, z0, x1, z1 = s.pad.bounds
    if x1 - x0 > 96 or z1 - z0 > 96:
        raise ValueError(f"{s.entrance}: unbounded apron")
    domain, height, approach = {}, {}, set()
    for x in range(floor(x0), ceil(x1)):
        for z in range(floor(z0), ceil(z1)):
            p = x, z
            w, d = s.local(x + 0.5, z + 0.5)
            if w > s.width_m / 2 + s.edge_m or d < -s.back_m or d >= s.depth_m + 1:
                continue
            if not s.pad.covers(Point(x + 0.5, z + 0.5)):
                continue
            if not usable(p):
                if w <= s.width_m / 2 and d > 0.1:
                    raise ValueError(f"{s.entrance}: invalid dry host at {p}")
                continue
            if d >= s.depth_m:
                if w <= s.width_m / 2:
                    approach.add(ground(p))
                continue
            domain[p] = 0
            height[p] = round(s.height(x + 0.5, z + 0.5) * 8)
    if not domain or len(approach) != 1:
        raise ValueError(f"{s.entrance}: missing or uneven stair toe")
    datum = approach.pop()
    if any(not datum - 8 <= ground(p) <= datum for p in domain):
        raise ValueError(f"{s.entrance}: pad outside declared entry grade")
    targets = {p: datum + h for p, h in height.items()}
    # Preserve a flat landing and taper the lateral shoulder of a filled last
    # row against any existing depression. Keep all untouched neighbours fixed.
    bounds = [
        (p, ground(n) + 3, n)
        for p in domain
        for n in neighbours(*p)
        if n not in domain and not occupied(n)
    ]
    hi, _ = envelope(domain, bounds, 1, 3)
    # One shallow shoulder outside the design width prevents a side-on
    # half-metre step without clipping the level central tread.
    lo, _ = envelope(domain, [(p, h, p) for p, h in targets.items()], -1, 3)
    result = {p: max(ground(p), min(lo[p], hi.get(p, lo[p]))) for p in targets}
    for p, h in result.items():
        w, d = s.local(p[0] + 0.5, p[1] + 0.5)
        if h < ground(p) or (w < s.width_m / 2 - 1 and h != targets[p]):
            raise ValueError(f"{s.entrance}: no safe landing at {p}")
        for n in neighbours(*p):
            if not occupied(n) and abs(h - result.get(n, ground(n))) > max(
                3, abs(ground(p) - ground(n))
            ):
                raise ValueError(f"{s.entrance}: abrupt new boundary {p} to {n}")
    if not set(round(i * s.rise_m * 8) for i in range(1, s.rises + 1)) <= {
        h - datum for h in result.values()
    }:
        raise ValueError(f"{s.entrance}: incomplete treads")
    return {p: h for p, h in result.items() if h != ground(p)}


def cut_tread(s, p, full_ticks):
    """Clip a slant nosing at 1/8 m, preserving its datum and lateral ties.

    Based on the west entry study e0dc0fe. The authored stair rises from the
    existing approach, not down through that surface. Never hide a dirt hole
    behind a zero-height slice or cut the backing of a repaired depression.
    """
    if s.bearing_deg % 90 == 0:
        return None
    x, z = p
    w, d = s.local(x + .5, z + .5)
    if (w + .75 > s.width_m / 2 or d < .75 or
            full_ticks != round(s.height(x + .5, z + .5) * 8)):
        return None
    boxes, active = [], {}
    for j in range(8):
        line = [max(1, round(8 * s.height(x + (i + .5) / 8, z + (j + .5) / 8)))
                for i in range(8)]
        start, previous, active = 0, active, {}
        for cap, group in groupby(line):
            end = start + len(list(group))
            key = start, end, cap
            if key in previous:
                bounds = previous[key]
                bounds[5] = (j + 1) / 8 - .5
            else:
                bounds = [start / 8 - .5, -.5, j / 8 - .5, end / 8 - .5, cap / 8 - .5,
                          (j + 1) / 8 - .5]
                boxes.append(bounds)
            active[key] = bounds
            start = end
    return boxes if len(boxes) > 1 else None


def finish_entries(root, mod, header):
    if not (root / "twin/landscape/entry-steps").is_dir():
        return
    layers = load_layers(root, names=("entrances", "surfaces"))
    origin = header["origin_easting_northing"]
    planes = read_planes(mod / "campus.bin", header["w"], header["h"])
    path = mod / "finished.json"
    data = json.loads(path.read_bytes())
    mats = json.loads((mod / "materials.json").read_bytes())["materials"]
    landmarks = json.loads((mod / "landmarks.json").read_bytes())
    blocked = {(x, z) for x, z, _, _ in data["columns"]}
    blocked.update(
        (x, z) for x, _, z, *_ in json.loads((mod / "vegetation.json").read_bytes())["anchors"]
    )
    blocked.update((x, z) for x, _, z in landmarks["solid"] + landmarks.get("covered", []))
    blocked.update((x, z) for (x, _, z), _ in landmarks.get("shaped", []))
    mounts = [p["pos"] for sub in landmarks["subjects"] for p in sub["parts"]]

    def cell(p):
        i, j = p[0] - header["x0"], p[1] - header["z0"]
        if not 0 <= i < header["w"] or not 0 <= j < header["h"]:
            raise ValueError("step reaches raster boundary")
        return j, i

    def ground(p):
        return int(planes["ground"][cell(p)]) * 8 + 4

    def occupied(p):
        return bool(planes["building"][cell(p)])

    def usable(p):
        i = cell(p)
        return (
            not occupied(p)
            and p not in blocked
            and planes["water"][i] == MISSING
            and SURFACES[planes["surf"][i]] in {"paving", "path", "steps"}
        )

    for s in entry_steps(root, layers, lambda geom: project_local(geom, origin)):
        tops = step_tops(s, ground, occupied, usable)
        if any((x, z) in tops and y * 8 - 4 < tops[x, z] for x, y, z in mounts):
            raise ValueError(f"{s.entrance}: stair would bury a mesh anchor")
        for x, z in sorted(tops):
            top = tops[x, z]
            y, cap = (top - 5) // 8 + 1, (top - 5) % 8 + 1
            face, tread = (mats[k]["texture"] for k in (s.face, s.tread))
            key = f"tread_{cap}_{s.face}_{s.tread}".replace("-", "_")
            node = [SURFACES.index("steps"), cap, face, tread]
            boxes = cut_tread(s, (x,z), top - ground((x,z)))
            if boxes:
                if any(b[4] > .5 for b in boxes) or top - ground((x,z)) != cap:
                    raise ValueError(f"{s.entrance}: slant tread leaves the layer")
                node[1] = round((max(b[4] for b in boxes) + .5) * 8)
                node.append(boxes)
                key = "tread_cut_" + sha256(json.dumps(node).encode()).hexdigest()[:16]
            if data["nodes"].setdefault(key, node) != node:
                raise ValueError("ambiguous step finish")
            data["columns"].append([x, z, y, key])
            blocked.add((x, z))
    data["columns"].sort(key=lambda row: row[:2])
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")

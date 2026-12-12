"""Resolve metre-rounding seams on reviewed footways without moving their source."""
import json

import numpy as np
from shapely import buffer, union_all
from shapely.geometry import shape

from src.map.authored import project_local
from .format import MISSING, SURFACES
from .grade_seams import neighbours
from .marked_grade import settled_tops
from .materials import way_surface


# Endpoint caps and shoulders belong to the way class, not its texture.
# Park forks share a vertex with a separate, already walkable track.
_WALK_EDGES = {"pedestrian": ("round", "grass"), "track": ("flat", "green")}


def walk_columns(root, layers, origin, grid, fields, raw, blocked):
    """Finish both banks of false steps; leave actual risers and fixed supports alone.

    The selected ways supply the complete width, not a hard-coded lane or
    world coordinates. Blend only the first two metres of open turf; the
    outer tree line, water, reserved objects and all other materials are fixed.
    """
    source = root / "world/finished-walks.json"
    if not source.is_file():
        return {}
    ways = {f["properties"]["id"]: f for f in layers["ways"]}
    rules = json.loads((root / "twin/landscape/ground.json").read_bytes())["ways"]
    walks = {}
    selected = set(json.loads(source.read_bytes()))
    for key in sorted(selected):
        feature = ways.get(key)
        if not feature or feature["properties"]["kind"] not in _WALK_EDGES or not feature["geometry"]:
            raise ValueError(f"expected a mapped pedestrian way or park track for finished grade: {key}")
        way = project_local(shape(feature["geometry"]), origin)
        kind = feature["properties"]["kind"]
        walks.setdefault(kind, []).append(way)
    finishes = {kind: way_surface(kind, rules[kind]) for kind in walks}

    def domain(kind, extra):
        width = rules[kind]["width_m"] / 2
        cap, _ = _WALK_EDGES[kind]
        mask = grid.mask(union_all([buffer(way, width + extra, cap_style=cap) for way in walks[kind]]))
        return {(grid.x0 + int(i), grid.z0 + int(j)) for j, i in zip(*np.nonzero(mask), strict=True)}

    def index(p):
        i, j = p[0] - grid.x0, p[1] - grid.z0
        if not (0 <= i < grid.width and 0 <= j < grid.height):
            raise ValueError("finished walk reaches the edge of the packed world")
        return j, i

    def before(p):
        return int(fields["ground"][index(p)]) * 8 + 4

    def target(p):
        return int(round((raw[index(p)] + .5) * 8))

    def material(p):
        return SURFACES[fields["surf"][index(p)]]

    def dry(p):
        k = index(p)
        return (not fields["building"][k] and fields["water"][k] == MISSING
                and p not in blocked and not protected[k]
                and fields["ground"][k] == np.rint(raw[k]))

    # A pedestrian overlay can hide the steps material in the final raster.
    # Keep the explicit stair geometry and surveyed sports surface authoritative.
    steps = [buffer(project_local(shape(f["geometry"]), origin), rules["steps"]["width_m"] / 2)
             for f in layers["ways"] if f["properties"]["kind"] == "steps" and f["geometry"]]
    sports = [project_local(shape(f["geometry"]), origin) for f in layers["sports"] if f["geometry"]]
    # Keep the unchanged fork open, including shared cells at park junctions.
    if "track" in walks:
        adjacent = [buffer(project_local(shape(f["geometry"]), origin), rules["track"]["width_m"] / 2,
                           cap_style="flat") for key, f in ways.items() if key not in selected
                    and f["properties"]["kind"] == "track" and f["geometry"]]
    else:
        adjacent = []
    protected = grid.mask(union_all(steps + sports + adjacent))
    lanes = {p for kind in walks for p in domain(kind, 0)
             if material(p) == finishes[kind] and dry(p)}
    seam = {p for p in lanes for q in neighbours(*p)
            if q in lanes and abs(before(p) - before(q)) == 8
            and abs(raw[index(p)] - raw[index(q)]) < .125}
    if not seam:
        return {}
    # At most seven intermediate cells between fixed whole-block heights.
    influence = {(x+dx, z+dz) for x, z in seam for dx in range(-7, 8) for dz in range(-7, 8)}

    def shoulder(p, kind):
        if material(p) != _WALK_EDGES[kind][1] or not dry(p):
            return False
        # A green corner abutting a different path belongs to that approach:
        # leave it flush rather than creating a kerb on the unchanged fork.
        return kind != "track" or all(q in lanes or material(q) != finishes[kind]
                                     for q in neighbours(*p))

    cells = {p: 0 for kind in walks for p in domain(kind, 2) & influence
             if p in lanes or shoulder(p, kind)}
    # Consent to close a rounding seam is not permission to flatten a
    # neighbouring real kerb or an unrelated dry route.
    if any(abs(raw[index(p)] - raw[index(q)]) >= .125
           for p in cells for q in neighbours(*p) if q in cells):
        raise ValueError("finished walk contains a real grade break")
    tight = lanes | {n for p in lanes for n in neighbours(*p)}

    # Respect fixed green corners and tree bases one tick from the path.
    def continuity(p):
        return material(p) in finishes.values() or (p in tight and material(p) == "green")

    tops = settled_tops(cells, before, continuity, target, tight)
    return {p: [h, int(fields["surf"][index(p)])] for p, h in tops.items() if h != before(p)}

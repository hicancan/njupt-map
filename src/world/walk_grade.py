"""Resolve metre-rounding seams on reviewed footways without moving their source."""
import json

import numpy as np
from shapely import buffer, union_all
from shapely.geometry import shape

from src.map.authored import project_local
from .format import MISSING, SURFACES
from .grade_seams import neighbours
from .marked_grade import settled_tops


def walk_columns(root, layers, origin, grid, fields, raw, blocked):
    """Finish both banks of false steps; leave actual risers and fixed supports alone.

    The selected ways supply the complete width, not a hard-coded lane or
    world coordinates. Blend only the first two metres of plain grass; the
    outer tree line, water, reserved objects and all other materials are fixed.
    """
    source = root / "world/finished-walks.json"
    if not source.is_file():
        return {}
    ways = {f["properties"]["id"]: f for f in layers["ways"]}
    rules = json.loads((root / "twin/landscape/ground.json").read_bytes())["ways"]
    walk = []
    for key in json.loads(source.read_bytes()):
        feature = ways.get(key)
        if not feature or feature["properties"]["kind"] != "pedestrian" or not feature["geometry"]:
            raise ValueError(f"expected a mapped pedestrian way for finished grade: {key}")
        way = project_local(shape(feature["geometry"]), origin)
        walk.append((way, rules["pedestrian"]["width_m"] / 2))

    def domain(extra):
        mask = grid.mask(union_all([buffer(way, width + extra) for way, width in walk]))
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
    protected = grid.mask(union_all(steps + sports))
    lanes = {p for p in domain(0) if material(p) == "path" and dry(p)}
    seam = {p for p in lanes for q in neighbours(*p)
            if q in lanes and abs(before(p) - before(q)) == 8
            and abs(raw[index(p)] - raw[index(q)]) < .125}
    if not seam:
        return {}
    # At most seven intermediate cells between fixed whole-block heights.
    influence = {(x+dx, z+dz) for x, z in seam for dx in range(-7, 8) for dz in range(-7, 8)}
    cells = {p: 0 for p in domain(2) & influence
             if p in lanes or (material(p) == "grass" and dry(p))}
    # Consent to close a rounding seam is not permission to flatten a
    # neighbouring real kerb or an unrelated dry route.
    if any(abs(raw[index(p)] - raw[index(q)]) >= .125
           for p in cells for q in neighbours(*p) if q in cells):
        raise ValueError("finished walk contains a real grade break")
    tight = lanes | {n for p in lanes for n in neighbours(*p)}
    tops = settled_tops(cells, before, lambda p: material(p) == "path", target, tight)
    return {p: [h, int(fields["surf"][index(p)])] for p, h in tops.items() if h != before(p)}

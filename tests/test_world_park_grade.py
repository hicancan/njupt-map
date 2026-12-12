"""Check the whole mapped fork and protect the unchanged right turn."""
import json

import numpy as np
from shapely import buffer
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.columns import surfaces, terrain
from src.world.format import MISSING, SURFACES
from src.world.grade_seams import neighbours
from src.world.grid import Grid
from src.world.walk_grade import walk_columns


def test_park_tracks_cross_the_quantization_seam_without_raising_the_adjacent_walk():
    layers = load_layers(ROOT, names=("campuses", "terrain", "ways", "surfaces", "sports", "waters", "greens"))
    origin = origin_of(layers)
    grid = Grid(74, -536, 130, 122)

    def local(f):
        return project_local(shape(f["geometry"]), origin)

    raw, _, levels = terrain(layers, grid, local)
    surf, water = surfaces(ROOT, layers, grid, local, raw.copy(), levels)
    fields = dict(ground=np.rint(raw), water=water, surf=surf, building=np.zeros(grid.shape))
    # Fixed support immediately abutting the first branch; the grader has
    # no authority to move a tree base to make the verge easier to solve.
    tree = (106, -486)
    cols = walk_columns(ROOT, layers, origin, grid, fields, raw, {tree})
    ways = {f["properties"]["id"]: f for f in layers["ways"]}
    rule = json.loads((ROOT / "twin/landscape/ground.json").read_bytes())["ways"]["track"]

    def lane(number):
        f = ways["仙林/way/" + number]
        assert f["properties"]["kind"] == "track"
        mask = grid.mask(buffer(local(f), rule["width_m"] / 2, cap_style="flat"))
        return {(grid.x0 + i, grid.z0 + j) for j, i in zip(*np.nonzero(mask), strict=True)}

    def idx(p):
        return p[1] - grid.z0, p[0] - grid.x0

    def before(p):
        return int(fields["ground"][idx(p)]) * 8 + 4

    def top(p):
        return cols[p][0] if p in cols else before(p)

    for number, expected_cuts in (("1083", 3), ("1160", 4)):
        track = lane(number)
        cut = set()
        for p in track:
            for n in neighbours(*p):
                if SURFACES[surf[idx(n)]] != "concrete":
                    continue
                if before(p) < before(n):
                    assert 0 < raw[idx(n)] - raw[idx(p)] < .02
                    cut.add((p, n))
                assert abs(top(p) - top(n)) <= 1, (number, p, n)
        assert len(cut) == expected_cuts, (number, cut)

    for number in ("1084", "1328", "1161", "1162"):
        assert not (lane(number) & cols.keys()), number
    assert tree not in cols
    for p, (h, material) in cols.items():
        assert water[idx(p)] == MISSING
        assert surf[idx(p)] == material
        assert SURFACES[material] in {"concrete", "green"}
        for n in neighbours(*p):
            if "concrete" in (SURFACES[material], SURFACES[surf[idx(n)]]):
                assert abs(h - top(n)) <= 1, (p, n)
            else:
                # A metre contour outside the path may end at an immutable
                # verge; no new cliff and no untouched metre at the join.
                limit = 5 if abs(before(p) - before(n)) == 8 else 3
                assert abs(h - top(n)) <= limit, (p, n)

"""The bridge is a separate visible solid, never a dry mask painted over water."""
import json
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString, Point, box, shape
from shapely.ops import substring

from src.map.authored import load_layers, origin_of, project_local
from src.world.bridge import SIDES, plan
from src.world.format import MISSING
from src.world.grid import Grid

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "twin/landscape/world-context.json").read_bytes())["bridge"]


def columns(grid, lake):
    wet = grid.mask(lake)
    return dict(building=np.zeros(grid.shape, dtype=int),
                ground=np.where(wet, -19, -17), water=np.where(wet, -17, MISSING))


def test_lake_support_and_shores():
    layers = load_layers(ROOT, names=("campuses", "ways", "waters"))
    origin = origin_of(layers)
    geometry = {f["properties"]["id"]: project_local(shape(f["geometry"]), origin)
                for rows in layers.values() for f in rows
                if f["properties"]["id"] in (SPEC["way"], SPEC["approach_check_way"], SPEC["water"])}
    axis, check, lake = (geometry[SPEC[k]] for k in ("way", "approach_check_way", "water"))
    grid = Grid.around(axis, 6)
    fields = columns(grid, lake)
    original = {k: v.copy() for k, v in fields.items()}
    result = plan(axis, check, lake, SPEC, grid, fields, set())
    assert all(np.array_equal(original[k], v) for k, v in fields.items())
    wet = axis.intersection(lake)
    a, b = sorted(axis.project(Point(q)) for q in (wet.coords[0], wet.coords[-1]))
    assert wet.length == pytest.approx(55.42, abs=.01)
    footprint = substring(axis, a-SPEC["extension_m"], b+SPEC["extension_m"]).buffer(
        SPEC["deck_m"]/2, cap_style="flat")
    tops, posts, rail_count = {}, [], 0
    for x, z, h, depth, road, edges, post, bed in result["columns"]:
        p = Point(x+.5, z+.5)
        assert footprint.contains(p)
        assert (x, z) not in tops
        tops[x, z] = h
        if lake.contains(p):
            if bed:
                assert bed == -19 and depth == h
                posts.append(axis.project(p))
            else:
                assert h-depth >= 1 and depth/8 >= SPEC["deck_thickness_m"]
            for n, (dx, dz) in enumerate(SIDES):
                if not footprint.contains(Point(p.x+dx, p.y+dz)):
                    assert edges & (1 << n)
                    rail_count += 1
        else:
            assert depth == h and not bed
        if axis.distance(p) < 2:
            assert road and not edges
    assert rail_count > 80
    assert len(posts) == 8
    for q in SPEC["pier_fractions"]:
        assert sum(abs(d-a-q*(b-a)) < 1 for d in posts) == 2
    # Walk the full-width core of the bridge in both directions; no missing
    # supports over water and no hidden step from either original roadway.
    lo, hi = a-SPEC["extension_m"], b+SPEC["extension_m"]
    for j, i in zip(*grid.mask(axis.buffer(2)).nonzero()):
        x, z = grid.x0+i, grid.z0+j
        p = Point(x+.5, z+.5)
        h = tops.get((x, z), 0)
        if lake.contains(p):
            assert h > 0
        if axis.project(p) < lo or axis.project(p) > hi:
            assert h == 0
        for dx, dz in SIDES:
            assert abs(tops.get((x+dx, z+dz), 0) - h) <= 1


def test_reject_changed_crossing_or_occupied_host():
    axis = LineString([(0, 0), (48, 0)])
    lake = box(10, -10, 37, 10)
    grid = Grid.around(axis)
    fields = columns(grid, lake)
    with pytest.raises(ValueError, match="aligned"):
        plan(axis, LineString([(0, 1), (48, 1)]), lake, SPEC, grid, fields, set())
    with pytest.raises(ValueError, match="conflicts"):
        plan(axis, axis, lake, SPEC, grid, fields, {(7, 0)})
    fields["water"][0-grid.z0, 18-grid.x0] = MISSING
    with pytest.raises(ValueError, match="water"):
        plan(axis, axis, lake, SPEC, grid, fields, set())

"""Check that the continuous raised strip has an actual wall, not a floating veneer."""
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from src.world.grid import Grid
from src.world.hall_screens import check_seat


def seat(mutate=None, polygon=None):
    grid = Grid(0, 0, 7, 5)
    frame = SimpleNamespace(x=3.5, y=1.6, tx=1, ty=0, nx=0, ny=1)
    cells = {k: np.zeros(grid.shape, dtype=int) for k in ("ground", "building", "top", "base")}
    cells["building"][0, 1:6] = 1
    cells["top"][0, 1:6] = 9
    cells["base"][0, 1:6] = 1
    if mutate:
        mutate(cells)
    check_seat(box(1, 0, 6, 1.6) if polygon is None else polygon, frame,
               2.4, 3.85, 7.60, .26, 1, grid, cells, cells["base"])


def test_both_map_and_packed_wall_must_cover_entire_width():
    seat()
    with pytest.raises(ValueError, match="mapped backing"):
        seat(polygon=box(1, 0, 6, 1.6).difference(box(1.493, .7, 1.494, 1.75)))
    for name, bad in [("building", 2), ("base", 5), ("top", 8)]:
        with pytest.raises(ValueError, match="hang"):
            seat(lambda p: p[name].__setitem__((0, 1), bad))


def test_frontage_cannot_hide_or_overhang_walkway_at_head_height():
    def obstacle(p):
        p["building"][1, 5] = 2
        p["top"][1, 5] = 6

    with pytest.raises(ValueError, match="clearance"):
        seat(obstacle)
    with pytest.raises(ValueError, match="clearance"):
        seat(lambda p: p["ground"].__setitem__((1, 3), 2))


def test_west_connector_uses_three_bays_and_clears_the_ground_floor():
    from shapely.geometry import Point, Polygon, shape

    from src.map.authored import ROOT, load_layers, origin_of, project_local
    from src.world.columns import buildings
    from src.world.hall_screens import screens

    owner = "仙林/行政楼"
    layers = load_layers(ROOT, names=("campuses", "buildings", "building_forms"))
    origin = origin_of(layers)
    local = lambda g: project_local(g, origin)
    grid = Grid(-164, -871, 40, 35)
    ground = np.zeros(grid.shape, dtype=int)
    bld, base, top, _, ids, *_ = buildings(ROOT, layers, grid, lambda f: local(shape(f["geometry"])), ground)
    planes = {"ground": ground, "building": bld, "top": top}
    pieces = [parts for name, form, parts in screens(ROOT, layers, local, ids, grid, planes, base)
              if name == owner and form == f"form/{owner}/连体门厅"]
    (parts,) = pieces
    xyz = np.concatenate([p.positions for p in parts.values()])
    assert xyz[:, 2].min() == pytest.approx(3.85)
    assert xyz[:, 2].max() == pytest.approx(7.60)
    assert np.ptp(xyz[:, 1]) == pytest.approx(15.5)
    # Read the outermost front-facing triangles, not just the presence of a material.
    glass = np.asarray(parts["glass-dark"].positions)
    mid = (glass[:, 1].max()+glass[:, 1].min()) / 2
    for offset in (-4.9, -2.46, 0, 2.46, 4.9):
        visible = []
        for mat, part in parts.items():
            for tri in np.asarray(part.positions).reshape(-1, 3, 3):
                if np.ptp(tri[:, 0]) > 1e-6:
                    continue
                if Polygon(tri[:, 1:]).covers(Point(mid + offset, 5.4)):
                    visible.append((tri[0, 0], mat))
        assert min(visible)[1] == ("tile-white" if abs(offset) == 2.46 else "glass-dark")

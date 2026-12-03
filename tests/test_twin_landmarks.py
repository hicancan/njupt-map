"""Regressions for the south entrance and curved facade."""
from math import cos, sin, tau
import json
from pathlib import Path

from shapely import union_all
from shapely.geometry import Polygon, shape
from src.twin.facade_runs import paths


def test_unsplit_edges_remain_straight_by_default():
    ring = [(0, 0), (6, 0), (6, 10), (0, 10), (0, 0)]
    runs = list(paths(ring))
    assert [r.length for r in runs] == [6, 10, 6, 10]
    assert runs[0].face(3, 2)[:4] == (3, 0, 0, -1)


def test_closed_ring_keeps_spacing_through_seam():
    points = [(20*cos(tau*i/80), 20*sin(tau*i/80)) for i in range(80)]
    run, = paths(points+points[:1], 5)
    assert run.closed
    for t in (0, 32, run.length*.78, run.length):
        x,y,nx,ny,_ = run.face(t, 3.2)
        assert 19.92 < x*nx+y*ny < 20.1


def test_long_chord_splits_an_arc_that_crosses_first_vertex():
    ring = [(4,2), (3,3), (2,3.5), (0,4), (0,-4), (2,-3.5), (3,-3), (4,-2), (4,2)]
    runs = list(paths(ring, 4.1))
    assert len(runs) == 2
    assert sorted(len(run.points) for run in runs) == [2,8]
    assert sum(r.length for r in runs) == Polygon(ring).length


def test_hero_trees_in_green_not_water_or_buildings():
    root = Path(__file__).resolve().parents[1]
    def parse(layer):
        return json.loads((root/f'map/layers/{layer}.geojson').read_text())['features']
    greens = union_all([shape(f['geometry']) for f in parse('greens')])
    exclusions = union_all([shape(f['geometry']) for k in ('waters','buildings') for f in parse(k)])
    trees = json.loads((root/'twin/landscape/trees.geojson').read_text())['features']
    assert len(trees) > 200
    kinds = set()
    variants = set()
    for f in trees:
        a = f['properties']
        loc = shape(f['geometry'])
        assert greens.contains(loc) and not exclusions.covers(loc)
        kinds.add(a['species'])
        variants.add((a['species'], a['height_m'], a['crown_m'], a['seed']))
    assert kinds == {'camphor','willow','ginkgo'}
    assert len(variants) <= 9  # all trees reuse the shared mesh palette

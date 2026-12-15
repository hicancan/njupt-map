"""Regressions for the south entrance and curved facade."""
from math import cos, sin, tau
import json
from pathlib import Path

from shapely.geometry import Polygon, shape
from twinview_compile.facade_runs import paths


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


def test_hero_planting_is_deterministic_and_keeps_spatial_clearances():
    from collections import Counter
    from src.map.authored import project_local, load_layers
    from src.twin.__main__ import origin_of
    from twinview_compile.planting import plant, planting_zones

    root = Path(__file__).resolve().parents[1]
    layers = load_layers(root)
    origin = origin_of(layers)
    def local(g): return project_local(g, origin)
    campus = local(shape(layers['campuses'][0]['geometry']))
    def read(name):
        return json.loads((root / f'twin/landscape/{name}.json').read_text())
    rules, spec = read('ground'), read('planting')
    trees = plant(layers,local,rules,spec,campus)
    assert trees == plant(layers,local,rules,spec,campus)
    allowed, _ = planting_zones(layers,local,rules,spec,campus)
    assert len(trees) > 200 and all(allowed.contains(p) for p,_ in trees)
    assert all(p.distance(q) >= spec["minimum_spacing_m"] for i,(p,_) in enumerate(trees) for q,_ in trees[:i])
    assert all(a["species"] == "willow" for _,a in trees if a["rule"] == "shore")
    assert set(Counter(a["rule"] for _,a in trees)) == {"shore", "road", "green"}
    assert len({(a['species'], a['height_m'], a['crown_m'], a['seed']) for _,a in trees}) <= 9
    fixed = [trees[0][0]]
    assert all(p.distance(fixed[0]) >= spec["minimum_spacing_m"]
               for p,_ in plant(layers,local,rules,spec,campus,fixed=fixed))


def test_lowered_lake_replaces_interior_ground_across_tile_edges():
    from shapely.geometry import box
    from src.twin.ground import tiles

    lake = box(250., 2., 262., 10.)
    spec = {'drop_m': .5, 'bank_z_m': .08, 'water_material':'water', 'wall_material':'shore-masonry'}
    regions = tiles([('grass', box(0,0,512,20),0.)], (0,0,512,20), relief=[(lake,spec)])
    water_area = sum(Polygon([p[:2] for p in vertices]).area for tile in regions.values()
                     for part in [tile.get('water')] if part
                     for vertices in zip(*(iter(part.positions),)*3))
    assert water_area == lake.area
    for tile in regions.values():
        if not len(tile):
            continue
        if 'grass' in tile:
            pos = tile['grass'].positions
            assert all(Polygon([p[:2] for p in tri]).intersection(lake).area < 1e-8
                       for tri in zip(*(iter(pos),)*3))
        if 'shore-masonry' in tile:
            assert {v[2] for v in tile['shore-masonry'].positions} == {.08, .08-.5}
    assert 'shore-masonry' in regions[0,0] and 'shore-masonry' in regions[1,0]


def test_courtyard_reuses_the_instance_palette_and_scope():
    from shapely.geometry import box
    from twinview_compile.planting import plant

    campus = box(0,0,100,100)
    hole = box(10,10,60,60)
    model = Polygon(campus.exterior.coords, [hole.exterior.coords])
    layers = {k:[] for k in ('buildings','waters','sports','surfaces','ways','greens')}
    layers['buildings'] = [{"properties":{"id":"test"}, "geometry": model.__geo_interface__}]
    spec = {"bounds_m":[70,70,80,80],"seed":19,"building_clearance_m":3.,"water_clearance_m":1.,
            "way_clearance_m":.8,"minimum_spacing_m":6.,"roads":{}, "greens":{}}
    sources = [("test",model,{"species":"camphor","coverage":.14})]
    result = plant(layers,lambda g:g,{"ways":{}},spec,campus,courtyards=sources)
    assert len(result)>=2
    assert all(hole.buffer(-3).contains(p) and a['rule']=='courtyard' for p,a in result)

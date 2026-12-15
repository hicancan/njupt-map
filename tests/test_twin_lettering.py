"""Source-free, volumetric lettering and its real facade attachments."""
from collections import Counter
from itertools import pairwise
import json
import math
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, Polygon, shape
from shapely.ops import unary_union

from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.academic import _edge
from twinview_compile.building import Built
from twinview_compile.landmarks import colonnade
from twinview_compile.lettering import get, load, write
from twinview_compile.mesh import Part

ROOT = Path(__file__).resolve().parents[1]
VOCAB = ROOT/'twin/vocabulary'


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture(scope='module')
def signs():
    return load(VOCAB/'glyphs', read(VOCAB/'materials.json'))


def test_every_authored_sign_is_a_closed_solid_with_open_counters(signs):
    assert len(signs) >= 8
    for name, sign in signs.items():
        dst = Part(sign.material)
        yaw = .83
        x, y, bottom = 214., -149., 4.
        a, b = math.cos(yaw), math.sin(yaw)
        write(dst, sign, (x,y), (a,b), bottom)
        xyz = np.asarray(dst.positions)
        sx, sy = xyz[:,0]-x, xyz[:,1]-y
        local = np.round(np.c_[a*sx+b*sy, -b*sx+a*sy, xyz[:,2]-bottom], 8).reshape(-1,3,3)
        np.testing.assert_allclose(np.unique(local[:,:,1]), [-sign.depth_m/2,sign.depth_m/2], atol=1.e-8)
        assert np.ptp(local[:,:,2]) == pytest.approx(sign.height_m)
        front = local[np.all(local[:,:,1]<0,axis=1)]
        back = local[np.all(local[:,:,1]>0,axis=1)]
        cross = np.cross(local[:,1]-local[:,0],local[:,2]-local[:,0])
        assert np.all(np.linalg.norm(cross,axis=1)>1.e-10), name
        assert np.all(np.cross(front[:,1]-front[:,0],front[:,2]-front[:,0])[:,1]<0), name
        assert np.all(np.cross(back[:,1]-back[:,0],back[:,2]-back[:,0])[:,1]>0), name
        surface = unary_union([Polygon(t[:,[0,2]]) for t in front])
        assert surface.area == pytest.approx(sign.ink.area*sign.height_m**2, rel=1.e-7), name
        center = (sign.ink.bounds[0]+sign.ink.bounds[2])/2
        for polygon in sign.ink.geoms:
            for hole in polygon.interiors:
                p = Polygon(hole).representative_point()
                assert not surface.covers(Point((p.x-center)*sign.height_m,p.y*sign.height_m)), name
        directed = Counter()
        for t in local:
            vertices = list(map(tuple,t))
            directed.update(pairwise(vertices+[vertices[0]]))
        assert all(n == directed[(b,a)] for (a,b),n in directed.items()), name


def test_invalid_or_missing_outlines_do_not_trigger_a_substitute(tmp_path):
    path=tmp_path/'sample.json'
    sign=read(VOCAB/'glyphs/library-entry.json')
    for edit in (
        {'text':'invented'},
        {'depth_m':-1},
        {'material':'undefined'},
        {'glyphs':[{'character':'L','polygons':[{'outer':[[0,0],[1,1],[1,0],[0,1]],'holes':[]}]}]},
    ):
        path.write_text(json.dumps({**sign,**edit}))
        with pytest.raises(ValueError,match='sample.json'):
            load(tmp_path,read(VOCAB/'materials.json'))
    with pytest.raises(ValueError,match='unknown authored sign'):
        get({},'no-such-sign')


def test_same_gate_and_observation_geometry_with_or_without_roof_sign(signs):
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    forms = read(ROOT/'map/layers/building_forms.geojson')['features']
    solids = []
    for entry in forms:
        prop = entry['properties']
        if prop['building'] == '仙林/圆楼':
            g = shape(entry['geometry'])
            for p in getattr(g,'geoms',[g]):
                solids.append((project_local(p,origin),prop['base'],prop['top']))
    feature = next(spec for spec in read(ROOT/'twin/buildings/圆楼.json')['features']
                   if 'roof_sign' in spec)
    before = Built('仙林/圆楼',observation_part='south-gate')
    after = Built('仙林/圆楼',observation_part='south-gate')
    colonnade(before,{k:v for k,v in feature.items() if k!='roof_sign'}, solids)
    colonnade(after,feature,solids,signs)
    assert all(after.unique[k] == p for k,p in before.unique.items())
    assert set(after.unique) - set(before.unique) == {'lettering-brass@south-gate-lettering'}
    assert after.observation_part == 'south-gate'
    roof = after.unique['lettering-brass@south-gate-lettering']
    assert min(p[2] for p in roof.positions) == pytest.approx(feature['slab_interval_m'][1]+feature['roof_sign']['rise_m'])


def test_observed_vertical_signs_are_on_their_mapped_wall(signs):
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    for slug in ('文科楼','计算机学院、软件学院、网络空间安全学院','地理与生物信息学院'):
        grammar = read(ROOT/'twin/buildings'/f'{slug}.json')
        data, = [f for f in layers['buildings'] if f['properties']['id']==grammar['id']]
        wall = project_local(shape(data['geometry']),origin)
        spec, = grammar['academic_detail']['titles']
        sign = signs[spec['sign']]
        _, _, width = _edge(wall,spec['near_m'],'outer')
        distance = spec['along']*width
        assert min(distance,width-distance) > .5*sign.width_m
        assert 0 < spec['top_m']-sign.height_m < spec['top_m'] < data['properties']['height_m']

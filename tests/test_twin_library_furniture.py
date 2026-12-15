"""Map-anchored furniture and woodland retain useful access after compilation."""
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, Polygon, shape
from shapely import union_all

from src.map.authored import project_local, load_layers
from src.twin.__main__ import load_json, origin_of
from twinview_compile.forecourt import layout as forecourts, selected
from src.twin.ground import tiles
from twinview_compile.planting import Spacing, plant, planting_zones
from twinview_compile.site_furniture import campus_letter_sign, layout, sign_alphabet


ROOT = Path(__file__).resolve().parents[1]
LETTERS = sign_alphabet(load_json(ROOT/'twin/vocabulary/site-signs.json'))


@pytest.fixture(scope='module')
def context():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    local = lambda g:project_local(g,origin)
    read = lambda path:load_json(ROOT/'twin/landscape'/path)
    ground,entries = read('ground.json'),read('forecourts.json')
    plaza,beds = forecourts(layers,local,entries,ground)
    return layers,local,read,ground,entries,plaza,beds


def test_lawn_sign_extrudes_letters_with_real_p_counter(context):
    _,_,read,*_ = context
    p = read('site-furniture.json')[0]['letter_sign']['parameters']
    parts = campus_letter_sign(p, LETTERS)
    h,base,gap = p['height_m'],p['base_m'],p['gap_m']
    glyphs = p['text']
    widths = [LETTERS[c][0]*h+gap for c in glyphs]
    left = -(sum(widths)-gap)/2
    p0 = left+sum(widths[:glyphs.index('P')])
    negative_y = []
    for part in parts.values():
        positions,normals,_,_ = part.arrays()
        # The two actual front/back planes expose the hollow counter and render from either side.
        if part is parts['letters']:
            corners = positions.reshape(-1,3,3)
            for tri,n in zip(corners,normals[::3]):
                if n[1] < -.999:
                    negative_y.append(Polygon(tri[:,[0,2]]))
            assert np.any(normals[:,1] > .999)
            assert len(set(positions[:,1].round(3))) == 2
    ink = union_all(negative_y)
    assert ink.contains(Point(p0+.12*h,base+.7*h))
    assert not ink.covers(Point(p0+.42*h,base+.7*h))
    assert np.asarray(parts['accent'].positions)[:,2].min() == 0


def test_parking_retains_main_approach_and_compiled_lines(context):
    layers,local,read,ground,entries,plaza,_ = context
    config = read('site-furniture.json')
    surfaces,props = layout(layers,local,ground,entries,plaza,config,alphabet=LETTERS)
    assert layout(layers,local,ground,entries,plaza,config,alphabet=LETTERS)[1] == props
    paving = union_all([g for mat,g,_ in plaza if mat=='paving-grey'])
    sign, = [x for x in props if x.component == 'campus-letter-sign']
    assert (sign.x,sign.y,sign.z) == pytest.approx((-2.794, -175.977, .02),abs=.015)
    cycles = [x for x in props if x.component.startswith('parked-cycle')]
    assert 85 < len(cycles) < 140
    assert {x.component for x in cycles} == {'parked-cycle', 'parked-cycle-muted'}
    anchor, = selected(layers['entrances'],[config[0]['cycle_strips']['entrance']],local)
    assert all(paving.contains(Point(x.x,x.y)) and abs(x.y-anchor.y)>10.4 for x in cycles)
    assert min(x.x for x in cycles) < 38 and max(x.x for x in cycles) > 54
    white, = [g for m,g,_ in surfaces if m=='tile-white']
    black, = [g for m,g,_ in surfaces if m=='asphalt']
    assert white.area>3. and white.difference(black).area<1.e-8 and black.area>80.
    for f in layers['ways']:
        props=f['properties']
        if props['kind'] in ('entrance','crossing'):
            lane=local(shape(f['geometry'])).buffer(.9,cap_style=2)
            assert black.intersection(lane).area<1.e-6
    # This checks visible pack geometry, not just the configuration file's surface areas.
    bounds=union_all([g for _,g,_ in surfaces]).bounds
    compiled = tiles(surfaces,bounds,linework={(m,z) for m,g,z in surfaces})
    for mat,minimum in (('tile-white',40),('paint-grey',12)):
        assert sum(len(parts[mat]) for parts in compiled.values() if mat in parts)>=minimum


def test_woodland_stays_in_its_green_space_and_preserves_existing_trees(context):
    layers,local,read,ground,_,_,beds = context
    campus = local(shape(layers['campuses'][0]['geometry']))
    fixed = [local(shape(f['geometry'])) for f in read('trees.geojson')['features']]
    spec,woodlands = read('planting.json'),read('woodlands.json')
    previous = plant(layers,local,ground,spec,campus,fixed=fixed,front_beds=beds)
    results = plant(layers,local,ground,spec,campus,fixed=fixed,front_beds=beds,woodlands=woodlands)
    assert previous==results[:len(previous)]
    woods=results[len(previous):]
    profile,=woodlands
    border,= selected(layers['greens'],[profile['green']],local)
    allowed,_=planting_zones(layers,local,ground,{k:v for k,v in spec.items() if k != 'bounds_m'},campus)
    separation=Spacing(profile['minimum_spacing_m'])
    for pt in fixed+[pt for pt,_ in previous]:
        separation.add(pt)
    assert 900<len(woods)<1800
    assert sum(d['autumn'] for _,d in woods)==round(profile['autumn_fraction']*len(woods))
    assert set(d['species'] for _,d in woods)=={'camphor','ginkgo'}
    for pt,d in woods:
        assert d['rule']=='woodland' and not separation.near(pt)
        assert allowed.contains(pt) and border.contains(pt) and pt.y > -84
        separation.add(pt)

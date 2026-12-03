"""Life/public exteriors: footprints, clearance, fabric, and source boundaries."""
from pathlib import Path

import pytest
from shapely import union_all
from shapely.geometry import box

from src.map.authored import load_layers
from twinview_compile.building import Built, build
from twinview_compile.coarse import coarse_parts
from src.twin.__main__ import load_json
from twinview_compile.public_halls import frontage_position, roof_arc, sheltered_masses, stepped_hall

ROOT = Path(__file__).resolve().parents[1]


def test_stepped_hall_does_not_invent_area_or_global_height():
    footprint = box(-24,-41,24,41).difference(box(-18,-28,-10,-17))
    rows = stepped_hall([(footprint,0,12)], {'axis_from_east_deg':37,
        'middle_fraction':[.18,.82],'wing_height_fraction':2/3})
    assert union_all([g for g,_,_ in rows]).symmetric_difference(footprint).area < 1e-7
    upper = union_all([g for g,b,_ in rows if b>0])
    assert 0 < upper.area < footprint.area
    assert rows[0][1:] == (0,8) and max(h for _,_,h in rows) == 12
    with pytest.raises(ValueError): stepped_hall(rows, {'axis_from_east_deg':0,'middle_fraction':[.8,.3],'wing_height_fraction':.5})


def test_side_of_mapped_portal_and_soffit_bounds():
    g = box(-15,-30,15,30)
    assert frontage_position(g, 270, 0)[0] == pytest.approx(-15,abs=.01)
    assert frontage_position(g, 90, 0)[0] == pytest.approx(15,abs=.01)
    rows = sheltered_masses([(g,0,10.5),(g,10.5,10.8)],3.8)
    assert [b for _,b,_ in rows] == [3.8,10.5]
    built = build({'id':'test','map_clearance':True},{'levels':3},rows,{},[],{'components':{}})
    assert min(z for part in built.unique.values() for _,_,z in part.positions) == pytest.approx(3.8)
    eager = coarse_parts(rows, 'tile-white', 'roof-membrane', clearance_soffit=True)
    for p in (built.unique['tile-white'], eager['tile-white']):
        xyz,n,_,_ = p.arrays()
        assert any(abs(z-3.8)<.01 and norm[2]<-.99 for (x,y,z),norm in zip(xyz,n))


def test_clip_theatre_arc_and_validate_missing_form():
    g=box(-9,-8,9,8);out=Built('test')
    roof_arc(out,{'offset_m':[2,1],'radii_m':[12,9],'axis_from_east_deg':31,'rise_m':1.3,'material':'roof-terracotta'},[(g,0,13)])
    coords=out.unique['roof-terracotta'].positions
    assert coords and all(-8.41<=x<=8.41 and -7.41<=y<=7.41 and 13<=z<=14.31 for x,y,z in coords)
    with pytest.raises(ValueError,match='unknown mapped'):
        build({'id':'test','public_hall_details':[{'kind':'portal','source_form':'missing'}]}, {'levels':1},[(g,0,12)],{},[],{'components':{}})


def test_public_buildings_use_real_map_ids_no_guessed_service_or_shop_geometry():
    layers = load_layers(ROOT)
    records={f['properties']['id']:f for f in layers['buildings']}
    names=['一食堂','二食堂','三食堂','南四食堂','大学生活动中心','青春剧场','连廊','收发室','热水房',
           '建筑-027','建筑-031','建筑-043','建筑-046','建筑-050','建筑-094']
    grammars=[load_json(ROOT/'twin/buildings'/f'{n}.json') for n in names]
    form_ids={f['properties']['id']:f for f in load_json(ROOT/'map/layers/building_forms.geojson')['features']}
    for spec in grammars:
        assert spec['id'] in records
        for detail in spec.get('public_hall_details',[]):
            f=form_ids[detail['source_form']]
            assert f['properties']['building']==spec['id']
        if not spec['basis']['observations']:
            assert not spec['facades'] and not spec.get('public_hall_details')
    assert not (ROOT/'twin/buildings/学生事务服务中心.json').exists()
    assert records['仙林/连廊']['properties']['min_height_m']==3.8

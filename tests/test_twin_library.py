"""Atrium features must survive the source-free pack as geometry, not imagery."""
import json
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString, Point, box, shape
from shapely.ops import unary_union

from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.atrium import Frame, assemble, mapped_shells
from twinview_compile.building import Built
from twinview_compile.forecourt import layout, rail
from twinview_compile.landmarks import surface_details
from twinview_compile.lettering import load as load_signs
from twinview_compile.planting import plant

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT/path).read_bytes())


@pytest.fixture(scope='module')
def maps():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    local = lambda g:project_local(g,origin)
    records = {}
    for entry in read('map/layers/building_forms.geojson')['features']:
        p = entry['properties']
        if p['building']=='仙林/图书馆':
            geo=local(shape(entry['geometry']))
            records[p['id']]=[(poly,p['base'],p['top']) for poly in getattr(geo,'geoms',[geo])]
    return layers,local,records


def test_true_treads_under_paint_and_visible_court(maps):
    _,_,index=maps
    g=read('twin/buildings/图书馆.json')
    profile=g['terraced_atrium']
    assert len(mapped_shells(profile,index))==5
    out=Built(g['id'])
    signs = load_signs(ROOT/'twin/vocabulary/glyphs', read('twin/vocabulary/materials.json'))
    from twinview_compile.entry_transitions import resolve
    registry=read('map/terrain-grade.json')['entry_transitions']
    forms={k:(g['id'],unary_union([p for p,_,_ in vals])) for k,vals in index.items()}
    entry=resolve(registry,forms)[profile['entry_transition']]
    base_id=registry[0]['width_form']
    assert all(forms[base_id][1].equals(forms[f][1]) for f in entry.replace_forms)
    assert set(entry.replace_forms)=={base_id,'form/仙林/图书馆/61'}
    assert profile['canopy'] not in entry.replace_forms
    assemble(out,profile,index,[],g['wall'],signs,transition=entry)
    tread=out.unique[profile['riser_paint']]
    triangles=np.array(tread.positions).reshape(-1,3,3)
    normals=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    assert np.all(normals[:,0]<0) and np.allclose(normals[:,1:],0)
    assert len(set(triangles[:,:,0].ravel().round(3)))==36
    assert len(set(triangles[:,:,2].min(axis=1).round(3)))==36
    assert triangles[:,:,2].min()<.02 and triangles[:,:,2].max()>5
    canopy=profile['canopy']
    bounds=index[canopy][0][0].bounds
    # At the middle between stair and canopy, no support occupies the air.
    center=np.array([(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2])
    stone=np.array(out.unique[g['wall']].positions)
    assert not np.any((np.linalg.norm(stone[:,:2]-center,axis=1)<2)&(stone[:,2]>6)&(stone[:,2]<9))
    assert max(p[2] for p in out.unique[g['wall']].positions)==pytest.approx(index[profile['crown_cap']][0][2])
    glazed=[p for p in out.placements if p.component=='curtain-wall']
    assert len(glazed)==14*9 and len({(p.y,p.z) for p in glazed})==len(glazed)


def test_front_frame_orientation_and_bad_map_reference():
    for face,normal in [('W',(1,0)),('N',(0,-1)),('E',(-1,0)),('S',(0,1))]:
        frame=Frame(face)
        assert frame.xy(1,0)==normal
        assert frame.bounds(frame.poly(-4.,1.,6.,12.))==(-4.,1.,6.,12.)
    with pytest.raises(ValueError,match='missing|unknown'):
        mapped_shells({'shells':['no-such-form']},{})
    with pytest.raises(ValueError,match='discontinuous'):
        rail([LineString([(0,0),(0,1)]),LineString([(3,4),(3,5)])])


def test_front_grounds_do_not_erase_roads_or_open_lawn(maps):
    layers,local,_=maps
    ground=read('twin/landscape/ground.json')
    entries=read('twin/landscape/forecourts.json')
    pieces,beds=layout(layers,local,entries,ground)
    plaza=unary_union([p for mat,p,_ in pieces if mat=='paving-grey'])
    gates=unary_union([p for mat,p,_ in surface_details(layers,local,ground['landmark_detail'],plaza.envelope.buffer(10)) if mat=='paving-grey'])
    assert plaza.area>4000 and gates.intersection(plaza).area<1e-6
    assert plaza.distance(gates)<.01 and plaza.bounds[3]>-140
    assert not plaza.contains(Point(10,-193))    # lawn
    assert not plaza.contains(Point(103,-193))  # library
    assert plaza.contains(Point(46,-180))
    for f in layers['ways']:
        props=f['properties']
        rule=ground['ways'].get(props['kind'])
        if rule and rule['material']=='asphalt':
            line=local(shape(f['geometry']))
            if line.intersects(plaza.envelope):
                assert line.buffer(rule['width_m']/2,cap_style=2).intersection(plaza).area<1e-6
    spec=read('twin/landscape/planting.json')
    campus=local(shape(layers['campuses'][0]['geometry']))
    old=plant(layers,local,ground,spec,campus)
    new=plant(layers,local,ground,spec,campus,front_beds=beds)
    assert new[:len(old)]==old
    extra=new[len(old):]
    assert len(extra)>25 and all(tree['rule']=='forecourt' for p,tree in extra)
    assert all(not plaza.covers(p) and not box(-42,-225,32,-160).covers(p) for p,_ in extra)
    assert len(set((round(p.x,4),round(p.y,4)) for p,_ in new))==len(new)

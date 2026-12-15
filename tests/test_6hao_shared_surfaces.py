"""Half metres measured from genuine shared-surface edges are not a route."""
import pytest
from shapely.geometry import Point, LineString, box, mapping, shape
from shapely.ops import transform

from src.map.authored import load_layers, WGS_TO_M, M_TO_WGS
from src.map.indoor_nav import CORRIDOR_CLEARANCE_M, on_shared_surface


def test_partial_shared_patches_hold_real_authored_standing_disks_not_projected_jambs():
    layers=load_layers()
    public={f['properties']['id']:f for f in layers['places'] if f['properties'].get('corridor_arrivals')}
    h=public['仙林/中兴报告厅']['properties']['parent'].rsplit('/',1)[0]
    plates={f['properties']['parent']:f for f in layers['floor_plates']}
    floor_two=[]
    for n,minimum_venue_patch in [(1,74.1),(2,56.5)]:
        name=h+'/'+str(n)
        p=plates[name]
        assert p['properties']['coverage']=='partial'
        ground=transform(WGS_TO_M,shape(p['geometry']))
        assert ground.area>=minimum_venue_patch  # the trace is retained within a larger partial plate
        for pid, record in public.items():
            if record['properties']['parent']!=name:
                continue
            arrivals=record['properties']['corridor_arrivals']
            for a in arrivals:
                x=Point(WGS_TO_M(*a['stand']));j=Point(WGS_TO_M(*a['threshold']))
                assert ground.covers(x.buffer(CORRIDOR_CLEARANCE_M))
                assert .88<x.distance(ground.boundary)<1.21
                assert 1.0<j.distance(x)<1.30
                if n==2: floor_two.append(x)
    assert len(floor_two)==4
    corridor=LineString(floor_two)
    assert 21.4<corridor.length<21.8
    # Geometric witness only: the whole shared strip contains the body,
    # including the span between the two different venue frontages.
    assert transform(WGS_TO_M,shape(plates[h+'/2']['geometry'])).covers(
        corridor.buffer(CORRIDOR_CLEARANCE_M))


def test_no_nearest_point_fallback_and_no_stance_across_a_partition():
    def geo(p): return mapping(transform(M_TO_WGS,p))
    def xy(x,y): return [float(v) for v in M_TO_WGS(600000+x,3600000+y)]
    plate=geo(box(600000,3600000,600010,3600005))
    def example(x):
        return [{'id':'venue','doors':[xy(x,2.5)],'thresholds':[xy(0,2.5)]}]
    assert on_shared_surface(example(1),plate,[])[0]['doors']==[xy(1,2.5)]
    for x in [-.01,.18,3]:
        with pytest.raises(ValueError):
            on_shared_surface(example(x),plate,[])
    # Stance itself is legal, near a jamb, but their sightline crosses a wall.
    with pytest.raises(ValueError):
        on_shared_surface(example(1),plate,[geo(box(600000.4,3600001,600000.55,3600004))])

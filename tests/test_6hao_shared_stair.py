"""A physical multi-storey stair is not proof of public exterior connectivity."""
from functools import reduce
import json
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.ops import transform
from wayfind_graph.indoor import IndoorPolicy, boundary_sites

from src.map.authored import load_layers, WGS_TO_M
from src.map.indoor_nav import CORRIDOR_CLEARANCE_M

ROOT = Path(__file__).resolve().parents[1]
BIND = ROOT/'bindings'/'6hao'


def test_only_one_observed_common_stair_per_floor_and_the_five_overlap():
    raw = json.loads((BIND/'shared-stair-audit.json').read_bytes())
    bid = json.loads((BIND/'exterior-registration.json').read_bytes())['building']
    layers = load_layers(ROOT)
    floor = lambda p: p['parent'].startswith(bid+'/')
    records = [f for f in layers['cores'] if floor(f['properties']) and f['properties']['kind'] == 'stairs']
    assert len(records) == 5
    assert {f['properties']['kind'] for f in records} == {'stairs'}
    assert {f['properties']['shaft'] for f in records} == {'共用楼梯'}
    def by_floor(items):
        return {int(f['properties']['parent'].rsplit('/',1)[1]):transform(WGS_TO_M,shape(f['geometry']))
                for f in items if floor(f['properties'])}
    stairs, plates = by_floor(records), by_floor(layers['floor_plates'])
    lifts = by_floor([f for f in layers['cores'] if f['properties']['kind'] == 'lift'])
    assert set(stairs) == set(plates) == {1,2,3,4,5}
    common = reduce(lambda g,h:g.intersection(h),stairs.values())
    assert abs(common.area-raw['five_way_stair_overlap_m2']) < .01 and common.area>8
    assert plates[1].geom_type == 'MultiPolygon'  # no invented fill between the two observed patches
    assert all(p.geom_type == 'Polygon' for n,p in plates.items() if n>1)
    for n, c in stairs.items():
        p=plates[n]
        assert p.covers(c)
        info=raw['storeys'][str(n)]
        assert abs(p.area-info['authored_partial_plate_m2'])<.02
        assert abs(c.area-info['core_area_m2'])<.02
        assert info['shared_open_side_width_m']>2*CORRIDOR_CLEARANCE_M
        assert info['candidate_spread_outside_observed_contact_m']==0
        w=p.difference(c).difference(lifts[n]);body=w.buffer(-CORRIDOR_CLEARANCE_M)
        sites=boundary_sites(c,w,IndoorPolicy())
        # A long but hairline-wide polygon caused by rounding the same edge in
        # isolation is not a landing. Every potential solver contact must have
        # an immediately adjacent body-width shared passage.
        assert sites and all(s.distance(body)<CORRIDOR_CLEARANCE_M+.018 for s in sites)
        if n==2:
            feet=[Point(WGS_TO_M(*a['stand'])) for f in layers['places']
                  if f['properties'].get('parent')==bid+'/2' for a in f['properties'].get('corridor_arrivals',[])]
            comps=list(body.geoms) if body.geom_type=='MultiPolygon' else [body]
            assert len(feet)==4 and any(all(part.covers(foot) for foot in feet)
                and all(site.distance(part)<CORRIDOR_CLEARANCE_M+.018 for site in sites) for part in comps)


def test_multiple_observations_not_claimed_for_single_view_storey():
    data=json.loads((BIND/'shared-stair-audit.json').read_bytes())
    assert [r['source_views'] for r in data['storeys'].values()]==[2,2,1,2,3]
    assert data['storeys']['3']['independent_view_max_center_separation_m'] is None
    assert data['external_route_accepted_here'] is False and data['additional_lifts_assumed']==0

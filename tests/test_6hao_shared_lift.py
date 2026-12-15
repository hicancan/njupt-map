"""Do not equate a pictured public passenger lift with an exterior accessible route."""
from functools import reduce
import json
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import transform
from wayfind_graph.indoor import IndoorPolicy, boundary_sites

from src.map.authored import load_layers,WGS_TO_M
from src.map.indoor_nav import CORRIDOR_CLEARANCE_M,XY_ROUNDING_M

ROOT=Path(__file__).resolve().parents[1]
BIND=ROOT/'bindings'/'6hao'


def test_five_picture_backed_lift_thresholds_each_use_its_body_clear_waiting_area():
    k=json.loads((BIND/'exterior-registration.json').read_bytes())['building']
    a=json.loads((BIND/'shared-lift-audit.json').read_bytes()); L=load_layers(ROOT)
    def floors(layer, kind=None):
        records=[f for f in L[layer] if f['properties']['parent'].startswith(k+'/')
                 and (kind is None or f['properties']['kind']==kind)]
        assert len(records)==5 and {r['properties']['parent'].rsplit('/',1)[1] for r in records}==set('12345')
        return {int(f['properties']['parent'].rsplit('/',1)[1]):transform(WGS_TO_M,shape(f['geometry'])) for f in records}
    lifts,stairs,plates=floors('cores','lift'),floors('cores','stairs'),floors('floor_plates')
    assert a['modeled_passenger_lifts']==1 and not a['external_route_or_current_service_verified']
    common=reduce(lambda c,d:c.intersection(d),lifts.values())
    assert abs(common.area-a['five_way_lift_overlap_m2'])<.01 and common.area>1.4
    for n,cab in lifts.items():
        stair,plate=stairs[n],plates[n];r=a['storeys'][str(n)]
        assert plate.covers(cab) and plate.covers(stair) and not cab.intersects(stair)
        assert .95<r['schematic_opening_width_m']<1.1 and r['actual_solver_contact_to_opening_m']<XY_ROUNDING_M
        assert r['jamb_to_cabin_edge_adjustment_m']<.09 and r['same_body_component_as_stair']
        walk=plate.difference(stair.union(cab));sites=boundary_sites(cab,walk,IndoorPolicy())
        assert len(sites)==1
        body=walk.buffer(-CORRIDOR_CLEARANCE_M)
        parts=list(body.geoms) if body.geom_type=='MultiPolygon' else [body]
        assert any(part.distance(sites[0])<CORRIDOR_CLEARANCE_M+XY_ROUNDING_M
                   and part.distance(stair)<CORRIDOR_CLEARANCE_M+XY_ROUNDING_M for part in parts)

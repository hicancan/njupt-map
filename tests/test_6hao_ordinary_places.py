"""An evidenced public-venue stop is not permission to enter, or a ready route."""
import json

import pytest
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import transform

from src.map.authored import load_layers, WGS_TO_M
from src.map.build_authored import OUT
from src.map.indoor_nav import place_arrivals
from src.map.place_levels import resolved_place_parents

HALL = '仙林/中兴报告厅'
MID = '仙林/学科楼中会议室'
BIG = '仙林/学科楼大会议室'


def test_the_three_named_places_have_distinct_labels_and_five_schematic_stops():
    layers=load_layers()
    buildings={f['properties']['id']:f for f in layers['buildings']}
    places={f['properties']['id']:f for f in layers['places']}
    bid=places[HALL]['properties']['parent'].rsplit('/',1)[0]
    floors=resolved_place_parents(layers)
    stops=place_arrivals(layers['places'],buildings)
    assert any(x['id']==HALL for x in stops[bid+'/1'])
    assert {MID,BIG}<=set(x['id'] for x in stops[bid+'/2'])
    all_points=[]
    for rid,n,level in [(HALL,1,1),(MID,2,2),(BIG,2,2)]:
        f=places[rid]
        assert floors[rid]==bid+'/'+str(level)
        assert len(f['properties']['corridor_arrivals'])==n
        marker=transform(WGS_TO_M,shape(f['geometry']))
        shell=transform(WGS_TO_M,shape(buildings[bid]['geometry']))
        for pair in f['properties']['corridor_arrivals']:
            pos=pair['threshold']
            at=Point(WGS_TO_M(*pos))
            assert shell.contains(at) and at.distance(marker)>1
            all_points.append(tuple(pos))
    assert len(set(all_points))==5


def test_places_without_reachable_walking_surface_never_claim_room_arrival():
    # These are real compiled stdv5 precursor outputs, not a lookup fixture.
    entities={f['id']:f for f in json.loads((OUT/'entities.json').read_bytes())}
    network=json.loads((OUT/'network.json').read_bytes())
    assert not any(p.get('name') in {'中会议室','大会议室'} for p in network['landmarks'])
    for rid in (HALL,MID,BIG):
        f=entities[rid]
        parent=f['parent'].rsplit('/',1)[0]
        assert rid not in network['room_targets'] and rid not in network['targets']
        assert f['routing']['id'] == parent
        assert 'corridor_arrivals' not in f


def test_place_stops_reject_unknown_storey_outside_duplicate_and_bad_coordinates():
    b={'B':{'properties':{'id':'B','levels':2},'geometry':mapping(box(0,0,2,2))}}
    def places(parent='B/1',points=None):
        return [{'properties':{'id':'meeting','parent':parent,'corridor_arrivals':points},'geometry':mapping(Point(1,1))}]
    record={'threshold':[.3,.5],'stand':[.31,.5]}
    assert place_arrivals(places(points=[record]),b)['B/1']==[
        {'id':'meeting','doors':[record['stand']],'thresholds':[record['threshold']]}]
    for floor,points in [('B/3',[record]),('unlocated',[record]),('B/1',[{**record,'stand':[0,3]}]),
                         ('B/1',[record,record]),('B/1',[]),('B/1',[{**record,'stand':[float('nan'),1]}]),
                         ('B/1',[{**record,'stand':[True,1]}]),('B/1',[[1,1]])]:
        with pytest.raises(ValueError):
            place_arrivals(places(floor,points),b)



def test_supported_place_has_a_general_target_but_does_not_become_a_fake_room():
    from wayfind_graph import with_indoor
    from src.map.indoor_nav import separate_place_targets
    from shapely.geometry import mapping, box
    # Synthetic contract test, intentionally distinct from field acceptance.
    world = {'format':'wayfind-graph/1','flags':{'walk':1,'bike':2},
             'nodes':[[-5,5],[0,5]],'edges':[[0,1,5.,3,-1]],'shapes':[[]],'names':[],
             'landmarks':{},'entrances':{'B/entry':1},'targets':{'B':[1]},'stats':{}}
    floor = {'building':'B','level':1,'height_m':0,'plate':mapping(box(0,0,10,10)),
             'rooms':[{'id':'public-venue','doors':[[8,5]]}],'cores':[]}
    entry = {'id':'B/entry','building':'B','level':1,'position':[0,5],'outdoor_node':1}
    graph,qa=with_indoor(world,[floor],[entry],
                         to_metric=lambda x,y:(x,y),from_metric=lambda x,y:(x,y),
                         outdoor_height=lambda x,y:0)
    assert 'public-venue' in graph['room_targets']
    assert separate_place_targets(graph,qa,{'public-venue'},world)=={'public-venue'}
    assert 'public-venue' not in graph['room_targets'] and graph['stats']['indoor_rooms']==0
    assert 'public-venue' not in qa['rooms'] and 'public-venue' in qa['places']
    nodes=[graph['nodes'][i] for i in graph['targets']['public-venue']]
    assert nodes and all(n[2:]==[1,0,'B'] for n in nodes)

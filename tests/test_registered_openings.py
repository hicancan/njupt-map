import unittest
from copy import deepcopy
from unittest.mock import patch
from shapely.geometry import mapping
from src.map.indoor_nav import plan_inputs
from shapely.geometry import box
from src.map.openings import opening, room_access_points, scene_openings
from twinview_compile import doors
from twinview_compile.building import storeys


def feature(props, geom):
    return {'type': 'Feature', 'properties': props, 'geometry': geom}


def threshold(identifier, parent, xy, desc=None):
    p = dict(id=identifier, parent=parent)
    if desc is not None:
        p['opening'] = desc
    return feature(p, dict(type='Point', coordinates=xy))


class RegisteredOpeningsTest(unittest.TestCase):
    def setUp(self):
        self.b = 'campus/b'; self.f = self.b + '/1'; self.r = 'campus/room'
        self.desc = {'width_m': .9, 'height_m': 2.1}
        self.room = threshold(self.r+'/door/01', self.r, [4, 2], self.desc)
        self.entry = threshold(self.b+'/entrance/01', self.b, [5, 0], self.desc)
        self.layers = {'rooms': [feature({'id': self.r,'parent':self.f}, None)],
                       'buildings': [feature({'id':self.b,'levels':1}, None)],
                       'entrances':[self.entry], 'room_doors':[self.room]}

    def test_one_authored_point_reaches_both_dynamic_inputs(self):
        l = self.layers
        for x in (4, 6):
            self.room['geometry']['coordinates'][0] = x
            graph = room_access_points(l['room_doors'], {self.r})
            scene = scene_openings(l)
            self.assertEqual(graph[self.r], [[x,2]])
            room = next(f for f in scene if 'room' in f['properties'])
            self.assertEqual(room['geometry']['coordinates'], graph[self.r][0])
            self.assertEqual(room['properties']['floor'], self.f)
            self.assertTrue(room['properties']['inferred'])
            terrain = type('Terrain', (), {'active': True, 'ground': lambda *a:0})()
            floor = box(0,0,10,10)
            rows, held = doors.resolve(scene, records={self.b: feature({'levels': 1, 'height_m':3.6, 'storey_heights_m':[3.6]},None)},
                rooms=[(self.r,self.f,box(2,2,8,8))], plates={self.f:floor}, footprints={self.b:floor},
                masses={self.b:[(floor,0.,3.6)]}, bases={self.b:0.},terrain=terrain,local=lambda p:p,storeys=storeys)
            self.assertEqual(held,{})
            self.assertEqual(len(rows),2)
            actual=next(r for r in rows if r.get('room')==self.r)
            self.assertEqual(actual['anchor'], [x,2])
            self.assertAlmostEqual((actual['span'][0][0]+actual['span'][1][0])/2,x)
            self.assertEqual(actual['base_m'], 0.)

    def test_coordinates_never_substitute_for_missing_dimensions(self):
        for f in (self.room,self.entry):
            f['properties'].pop('opening')
        self.assertEqual(scene_openings(self.layers), [])
        self.assertEqual(room_access_points([self.room],{self.r})[self.r],[[4,2]])

    def test_sole_closed_room_is_explicitly_non_routable_but_remains_visible(self):
        self.room['properties']['opening'] = dict(self.desc, closed=True)
        self.assertEqual(room_access_points([self.room], {self.r}),{self.r:[]})
        row = next(f for f in scene_openings(self.layers) if f['properties'].get('room'))
        self.assertIs(row['properties']['closed'],True)
        other=threshold(self.r+'/door/02',self.r,[6,2],dict(self.desc))
        self.assertEqual(room_access_points([self.room,other],{self.r}),{self.r:[[6,2]]})
        self.entry['properties']['opening']=dict(self.desc,closed=True)
        self.assertTrue(opening(self.entry)['closed'])

    def test_routing_excludes_a_closed_entry_but_preserves_exterior_destination(self):
        l = self.layers
        plate = mapping(box(0, 0, 10, 10))
        l['buildings'][0]['geometry'] = plate
        l['buildings'][0]['properties'].update(height_m=3.6, storey_heights_m=[3.6])
        l.update(campuses=[feature({'id': 'c'}, plate)], cores=[],
                 floor_plates=[feature({'parent':self.f}, plate)])
        terrain = type('Terrain',(),{'active':True, 'grade_range':lambda *a:(0.,0.),
                           'ground':lambda *a:0., 'domain':box(-10,-10,20,20)})()
        eid = self.entry['properties']['id']
        public = {'entrances':{eid:0},'nodes':[[5,0]]}
        with (patch('src.map.indoor_nav.origin_of',return_value=(0,0)),
              patch('src.map.indoor_nav.project_local',side_effect=lambda g,o:g),
              patch('src.map.indoor_nav.WGS_TO_M',side_effect=lambda x,y:(x,y)),
              patch('src.map.indoor_nav.mapped_terrain',return_value=(terrain,[]))):
            open_plan = plan_inputs(l, public, None)
            self.assertEqual([e['id'] for e in open_plan[1]], [eid])
            self.entry['properties']['opening'] = dict(self.desc,closed=True)
            closed_plan = plan_inputs(l, public, None)
        self.assertEqual(closed_plan[1], [])
        self.assertEqual(closed_plan[3][eid]['reason'],'registered_opening_closed')
        self.assertEqual(public['entrances'][eid],0)
        self.assertTrue(next(o['properties']['closed'] for o in scene_openings(l) if 'entrance' in o['properties']))

    def test_null_or_malformed_never_invent_default_geometry(self):
        for descriptor in [None,{}, {'width_m':True,'height_m':2.1},dict(self.desc,leaves=1.5),
                          dict(self.desc,closed='yes'),dict(self.desc,width_m=float('inf')),dict(self.desc,extra=1)]:
            with self.subTest(descriptor=descriptor):
                q=deepcopy(self.room);q['properties']['opening']=descriptor
                with self.assertRaisesRegex(ValueError,'dimensions'):
                    opening(q)

    def test_orphan_or_wrong_storey_does_not_appear(self):
        self.entry['properties']['level'] = 2
        with self.assertRaisesRegex(ValueError,'storey'):
            scene_openings(self.layers)

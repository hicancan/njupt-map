import copy
import json
import unittest

from shapely.geometry import Point, box, mapping

from src.map.authored import ROOT, load_layers, project_local
from src.map.place_levels import contained, resolved_place_parents
from src.map.build_authored import routing_target_id
from src.twin.__main__ import origin_of
from src.twin.place_anchors import located_places


def feature(pid, g, **kw):
    return {'type':'Feature','properties':{'id':pid, **kw},'geometry':mapping(g)}


class PlaceLevelTests(unittest.TestCase):
    def test_no_projection_across_gaps_overlaps_or_floor_bounds(self):
        b = feature('X/Canteen',box(0,0,10,10),levels=3,height_m=12)
        p = feature('X/Cafe',Point(6,2),parent='X/Canteen/2')
        outside = feature('X/Bus',Point(-.1,4))
        layers={'buildings':[b],'places':[p,outside]}
        self.assertEqual(resolved_place_parents(layers),{'X/Cafe':'X/Canteen/2'})
        self.assertEqual(contained(layers),{'X/Cafe':'X/Canteen'})
        for invalid in ('X/Canteen','X/Canteen/4','X/Canteen/0','X/Other/1','X/Canteen/02','X/Canteen/'):
            wrong=copy.deepcopy(p);wrong['properties']['parent']=invalid
            with self.assertRaises(ValueError):resolved_place_parents({**layers,'places':[wrong]})
        with self.assertRaises(ValueError):
            resolved_place_parents({**layers,'places':[feature('X/Bus',Point(-.1,4),parent='X/Canteen/1')]})
        other = feature('X/Two',box(5,0,7,10),levels=1,height_m=4)
        with self.assertRaises(ValueError):
            resolved_place_parents({**layers,'buildings':[b,other]})
        out=located_places(layers,{'X/Canteen':b},{},{'X/Canteen':{'storeys':{'levels_m':[5,4,3]}}},lambda g:g)
        self.assertEqual(out,[{'id':'X/Cafe','floor':'X/Canteen/2','position_m':[6.,2.,5.]}])

    def test_authoritative_floor_route_chain_and_evidence(self):
        layers=load_layers(ROOT)
        parents=resolved_place_parents(layers)
        claims=json.loads((ROOT/'bindings/place-levels.json').read_bytes())['claims']
        obs={r['id']:r for r in map(json.loads,(ROOT/'observations/providers/amap/仙林/places.jsonl').read_text(encoding='utf8').splitlines())}
        amap={r['poi']:r.get('map') for r in json.loads((ROOT/'bindings/amap.json').read_bytes())}
        expected={'仙林/图书馆瑞幸咖啡':'仙林/图书馆/1','仙林/一食堂库迪咖啡':'仙林/一食堂/1','仙林/匠心卤':'仙林/三食堂/2','仙林/罗森便利店':'仙林/三食堂/2'}
        self.assertTrue(set(expected).issubset({c['place'] for c in claims}))
        for c in claims:
            if c['place'] not in expected:
                continue
            self.assertEqual(amap[c['poi']],c['place'])
            self.assertIn('层' if c['place']!='仙林/罗森便利店' else '楼', obs[c['poi']]['address'])
            self.assertEqual(parents[c['place']],expected[c['place']])
            b=expected[c['place']].rsplit('/',1)[0];fid=expected[c['place']]
            lookup={k:feature(k,Point(0,0),kind=t,**({'parent':p} if p else {})) for k,t,p in [(c['place'],'place',fid),(fid,'floor',b),(b,'building',None)]}
            self.assertEqual(routing_target_id(c['place'],lookup),b)
        self.assertEqual(parents['仙林/三食堂库迪咖啡'], '仙林/三食堂/2')
        records={f['properties']['id']:f for f in layers['buildings']}
        origin=origin_of(layers);local=lambda g:project_local(g,origin)
        yes=located_places(layers,records,{}, {},local)
        anchors={i['id']:i for i in yes}
        self.assertTrue(set(expected).issubset(anchors))
        self.assertNotIn('仙林/三食堂库迪咖啡', anchors)
        self.assertEqual(anchors['仙林/罗森便利店'].get('floor_sector'),'north')
        self.assertFalse(any('door' in i or 'yaw' in i for i in yes))

    def test_outdoor_region_membership_preserves_independent_route_and_has_no_3d_floor(self):
        campus = feature('C',box(-4,-4,10,10),kind='campus')
        region = feature('C/garden',box(0,0,5,5),kind='area',name='Garden',parent='C')
        building = feature('C/B',box(6,6,8,8),kind='building',levels=1,height_m=4)
        kiosk = feature('C/P',Point(1,1),kind='place',parent='C/garden')
        stop = feature('C/S',Point(0,-2),kind='place',parent='C')
        layers={'campuses':[campus],'greens':[region],'buildings':[building],'places':[kiosk,stop]}
        parents=resolved_place_parents(layers)
        self.assertEqual(parents,{'C/P':'C/garden','C/S':'C'})
        entities={f['properties']['id']:f for f in [campus,region,building,kiosk,stop]}
        self.assertEqual(routing_target_id('C/P',entities),'C/P')
        self.assertEqual(routing_target_id('C/S',entities),'C/S')
        self.assertEqual(located_places(layers,{'C/B':building},{},{},lambda g:g),[])
        for point in (Point(9,1), Point(7,7), Point(-5,0)):
            with self.assertRaises(ValueError):
                resolved_place_parents({**layers,'places':[feature('C/P',point,parent='C/garden')]})
        with self.assertRaises(ValueError):
            resolved_place_parents({**layers,'places':[feature('C/P',Point(1,1),parent='C/garden',floor_sector='west')]})

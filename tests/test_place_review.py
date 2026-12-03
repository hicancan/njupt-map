import json
import unittest
from shapely.geometry import Point, box, shape, mapping
from src.map.authored import ROOT, load_layers
from src.map.place_levels import contained, resolved_place_parents
from src.map.build_authored import routing_target_id


def load(path):
    return json.loads((ROOT/path).read_bytes())


class PlaceReview(unittest.TestCase):
    def test_full_on_campus_disposition(self):
        l=load_layers();campus=shape(l['campuses'][0]['geometry']);inside=contained(l);parents=resolved_place_parents(l)
        source={f['properties']['id']:f['properties'] for f in l['places'] if campus.covers(shape(f['geometry']))}
        cohort=source.keys()-inside.keys()
        evidence=load('bindings/place-levels.json');review=load('bindings/place-review.json')
        outdoors={r['place'] for r in evidence['outdoors']}
        floors={r['place'] for r in evidence['claims'] if source[r['place']].get('position_scope')=='address'}
        partial={r['id'] for r in review['partial']};hold={r['id'] for r in review['unresolved']}
        sets=[outdoors,floors,partial,hold]
        self.assertEqual(set.union(*sets),cohort)
        self.assertEqual(sum(map(len,sets)),len(cohort))
        for r in review['partial']:
            self.assertEqual(parents.get(r['id']),r.get('precinct'))
        self.assertFalse(hold & parents.keys())
        self.assertEqual({x['place']:x['parent'] for x in evidence['outdoors']},{p:parents[p] for p in outdoors})
        for r in evidence['claims']:
            if 'parent' in r:self.assertEqual(parents[r['place']],r['parent'])
        self.assertEqual(parents['仙林/麦当劳'],'仙林/三食堂/2')
        self.assertEqual(parents['仙林/星巴克'],'仙林/梅苑')
        self.assertNotIn('仙林/南京中医药大学仙林校区邮政',parents)
        self.assertNotIn('仙林/天际网球',parents)
        self.assertNotIn('仙林/门诊部',parents)
        self.assertEqual(source['仙林/梅苑']['site_scope'],'precinct')
        entities={k:{'properties':{'kind':'place',**p}} for k,p in source.items()}
        entities['仙林']={'properties':{'id':'仙林','kind':'campus'}}
        self.assertEqual(routing_target_id('仙林/星巴克',entities),'仙林/星巴克')

    def test_documented_offset_is_not_a_nearest_floor_rule(self):
        def f(pid,g,**kw):return {'properties':{'id':pid,**kw},'geometry':mapping(g)}
        campus=f('C',box(118.9,32.0,118.95,32.1))
        b=f('C/B',box(118.91,32.01,118.911,32.011),levels=3)
        g=f('C/G',Point(118.9105,32.0099),site_scope='precinct',parent='C')
        base={'buildings':[b],'campuses':[campus]}
        marker=Point(118.9105,32.00995)
        def check(point=marker,**p):
            return resolved_place_parents({**base,'places':[g,f('C/P',point,**p)]}).get('C/P')
        self.assertIsNone(check())
        self.assertEqual(check(parent='C/B/2',position_scope='address'),'C/B/2')
        self.assertEqual(check(parent='C/G',position_scope='precinct'),'C/G')
        for pt,kw in [(marker,{'parent':'C/B/2'}),(marker,{'parent':'C/B/4','position_scope':'address'}),
                      (Point(118.92,32.02),{'parent':'C/B/1','position_scope':'address'}),
                      (Point(118.9105,32.0105),{'parent':'C/B/2','position_scope':'address'}),
                      (marker,{'parent':'C','position_scope':'address'}),(marker,{'position_scope':'address'}),
                      (marker,{'parent':'C/G','position_scope':'precinct','floor_sector':'west'}),
                      (marker,{'parent':'C/B','position_scope':'precinct'})]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):check(pt,**kw)

    def test_full_labels_in_reviewed_fifth_not_fourth_sheet(self):
        e=load('bindings/teaching4-room-floors.json')
        plans={f['source_id']:f for f in load(e['reviewed_linework'])['floorplans']}
        records=load('observations/catalog.json')['sources']
        by_floor={}
        for f in e['plans']:
            src=f['source_id']; sheet=plans[src]
            self.assertEqual(records[src]['sha256'],f['sha256'])
            self.assertEqual((sheet['source_sha256'],sheet['floor']),(f['sha256'],f['floor']))
            by_floor[f['floor']]={r['raw_label']:r for r in sheet['rooms']}
        parents={f['properties']['id']:f['properties']['parent'] for f in load_layers()['rooms']}
        for r in e['rooms']:
            lab=r['label'];self.assertNotIn(lab,by_floor[4])
            self.assertEqual(by_floor[5][lab]['region_id'],r['reviewed_region'])
            self.assertEqual(by_floor[5][lab]['observation_status'],'confirmed_context_label')
            self.assertEqual(parents[r['id']],r['floor'])

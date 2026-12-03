"""Authored context and bridge stay independent of search/routing and the first frame."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from shapely.geometry import LineString, box

from twinview_compile.ground_life import car, lamp
from twinview_compile.pack import read_packed_section
from twinview_compile.world_context import CONTEXT_BUILDING, bridge, pane, profile_kind, vertical_profile


ROOT = Path(__file__).resolve().parents[1]


class WorldRuleTests(unittest.TestCase):
    def test_mapped_heights_override_display_profiles(self):
        policy = json.loads((ROOT/'twin/landscape/world-context.json').read_bytes())['profile_policy']
        profiles = policy['profiles']
        self.assertEqual(vertical_profile({'height_m':61.2,'levels':18},profiles['small']),(61.2,18,'height_m'))
        self.assertEqual(vertical_profile({'levels':6},profiles['residential']),(19.2,6,'levels'))
        self.assertEqual(vertical_profile({},profiles['ordinary']),(10.8,3,'estimate'))
        self.assertEqual(profile_kind({'name':'住宅'},80,policy['name_groups']),'small')
        with self.assertRaises(ValueError):
            vertical_profile({'height_m':0},profiles['ordinary'])
        self.assertEqual(len(pane({'width_m':1.7,'height_m':1.3,'mount_m':5.0})['surface']),2)

    def test_bridge_eases_to_later_shared_lake_level(self):
        spec=json.loads((ROOT/'twin/landscape/world-context.json').read_bytes())['bridge']
        way=LineString([(0.,0.),(33.,0.)])
        lake=box(6.,-12.,27.,12.)
        class TestGrade:
            def ground(self,x,y): return -18.
            def height(self,x,y): return -16.8
        report=bridge(way,way,lake,spec,.08,lambda *_:None,TestGrade())
        self.assertGreater(report['adaptation_rise_m'],0.)
        self.assertGreaterEqual(report['min_overwater_underside_clearance_m'],.159)
        self.assertAlmostEqual(report['approach_z_m'][0],-17.905)
        self.assertTrue(all(z<-16.8 for z in report['visual_pier_bottoms_z_m']))

    def test_neutral_props_dimensions(self):
        rows=[p for part in car({}).values() for p in part.positions]
        x,y,z=([p[i] for p in rows] for i in range(3))
        self.assertAlmostEqual(max(x)-min(x),4.24)
        self.assertAlmostEqual(max(y)-min(y),1.78)
        self.assertAlmostEqual(max(z),1.34)
        self.assertEqual(max(p[2] for a in lamp({}).values() for p in a.positions),4.75)


class CampusWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        dest=Path(cls.tmp.name)
        subprocess.run([sys.executable,'-m','src.twin','--out',str(dest/'pack'),
                        '--world-report',str(dest/'review.json')],cwd=ROOT,check=True,capture_output=True)
        cls.result=json.loads((dest/'review.json').read_bytes())
        cls.manifest=json.loads((dest/'pack/manifest.json').read_bytes())
        cls.blob=(dest/'pack/twin.pack').read_bytes()

    def test_every_footprint_and_known_height_retained(self):
        expected={f['properties']['id']: f['properties'] for f in
                  json.loads((ROOT/'map/layers/context_buildings.geojson').read_bytes())['features']}
        rows={x['id']:x for x in self.result['context']['records']}
        self.assertEqual(set(rows),set(expected))
        self.assertEqual(len(rows),674)
        for key,value in expected.items():
            if 'height_m' in value:
                self.assertEqual(rows[key]['height_m'],value['height_m'])
                self.assertEqual(rows[key]['levels'],value['levels'])
                self.assertEqual(rows[key]['height_basis'],'height_m')
        self.assertTrue(all((r['panes']==0) for r in rows.values() if r['lod']=='shell'))
        self.assertTrue(all(r['id'] not in self.manifest['buildings'] for r in rows.values()))

    def test_label_metadata_comes_from_the_author_layers(self):
        from shapely.geometry import Point, shape
        from shapely.ops import transform
        from src.map.authored import WGS_TO_M
        layer_by_kind = {'way':'ways', 'water':'waters', 'green':'greens', 'sport':'sports',
                         'surface':'surfaces', 'context':'context_buildings'}
        names = {}
        for kind, layer in layer_by_kind.items():
            features = json.loads((ROOT/'map/layers'/f'{layer}.geojson').read_bytes())['features']
            for feature in features:
                if (text := feature['properties'].get('name')):
                    names.setdefault((kind,text), []).append(transform(WGS_TO_M, shape(feature['geometry'])))
        labels = self.manifest['labels']
        self.assertTrue(labels)
        for item in labels:
            kind, text = item['kind'], item['text']
            point = Point(*WGS_TO_M(*item['at'][:2]))
            authored = names[(kind,text)]
            self.assertIn(item['tier'], (1,2,3))
            if kind == 'way':
                self.assertLessEqual(min(line.distance(point) for line in authored), .02)
                self.assertTrue(0. <= item['bearing'] < 360.)
            else:
                self.assertTrue(any(part.contains(point) for part in authored))
                self.assertNotIn('bearing',item)
        self.assertGreater(len([item for item in labels if item['text'] == '仙境路']), 2)
        self.assertTrue(any(item['text'] == '鼎山' and item['kind'] == 'green' for item in labels))
        lake, = [item for item in labels if item['text'] == '中博湖' and item['kind'] == 'water']
        self.assertEqual((lake['tier'], lake['at'][2]), (1,-17.))

    def test_context_flag_is_not_a_campus_or_room_identity(self):
        def section(span):
            return read_packed_section(self.blob,span)
        self.assertFalse(any(r[10] & CONTEXT_BUILDING for r in section(self.manifest['eager'])[3]))
        count = 0
        for chunk in self.manifest['chunks']:
            flags=[r for r in section(chunk)[3] if r[10] & CONTEXT_BUILDING]
            self.assertTrue(all(r[8:11] == (65535,65535,CONTEXT_BUILDING) for r in flags))
            count += len(flags)
        self.assertEqual(count,2*self.result['context']['context_count']+self.result['context']['panes'])

    def test_bridge_and_ground_scenario_are_bounded(self):
        b=self.result['context']['bridge']
        self.assertTrue(b['aligns_existing_way'])
        self.assertAlmostEqual(b['over_water_m'],55.42,places=2)
        self.assertGreater(b['span_m'],b['over_water_m'])
        if 'shared_water_z_m' in b:
            self.assertGreater(b['min_overwater_underside_clearance_m'],0.)
            self.assertTrue(all(z<b['shared_water_z_m'] for z in b['visual_pier_bottoms_z_m']))
        self.assertGreater(self.result['context']['exterior_centreline_km'],20.)
        g=self.result['ground']
        self.assertTrue(g['scenario_not_live'])
        self.assertGreater(g['flower_area_m2'],20.)
        self.assertLessEqual(g['parked_cars'],g['marked_car_slots'])
        self.assertGreaterEqual(g['added_cycles'],1)
        self.assertGreaterEqual(g['lamps'],1)
        self.assertGreaterEqual(g['walkers'],1)


if __name__=='__main__':
    unittest.main()

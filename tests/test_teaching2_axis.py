"""Keep material zoning separate from footprint, facade rhythm and the independent skywalk."""
from copy import deepcopy
import importlib.util
import math
from pathlib import Path
import unittest
from unittest import mock

from twinview_compile.components import GENERATORS

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('teach2_check', ROOT/'bindings/campus-exterior/check_teaching_2.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class Teaching2Axis(unittest.TestCase):
    def test_scoped_pier_changes_finish_only(self):
        g, _, current, _ = check.collect()
        stock = deepcopy(g)
        stock['facades'] = [r for r in stock['facades'] if r.get('piers', {}).get('c') != 'pier-light']
        original = check.load
        with mock.patch.object(check, 'load', side_effect=lambda p: stock if p.name == '教2.json' else original(p)):
            before = check.collect()[2]
        signature = lambda p: ('pier' if p.component == 'pier-light' else p.component, p.x, p.y, p.z,
                               p.yaw, tuple(sorted(p.params.items())))
        self.assertEqual(list(map(signature, before)), list(map(signature, current)))
        self.assertTrue(any(p.component == 'pier-light' for p in current))
        for p in current:
            if p.component == 'pier-light':
                self.assertGreater(-math.sin(p.yaw), .7)  # outward normal faces east
        vocabulary = original(ROOT/'twin/vocabulary/components.json')
        first, second = [vocabulary[k] for k in ('pier', 'pier-light')]
        self.assertEqual(first['generator'], second['generator'])
        self.assertEqual(first['defaults'], second['defaults'])
        self.assertIs(GENERATORS[first['generator']], GENERATORS[second['generator']])
        self.assertEqual(second['materials'], {'body': 'concrete-light'})

    def test_split_and_shared_skywalk(self):
        g, forms, _, _ = check.collect()
        labels = [i for ids in g['observation_parts'].values() for i in ids]
        self.assertCountEqual(labels, forms.keys())
        self.assertEqual(len(g['observation_parts']), 3)
        corridor = check.load(ROOT/'twin/buildings/连廊.json')
        self.assertTrue(corridor['map_clearance'])
        self.assertNotIn(corridor['id'], g['observation_parts'])

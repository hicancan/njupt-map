import json
import unittest
from src.bindings.panoramas.air import ROOT
from src.bindings.panoramas.canteen import solve


class CanteenEvidenceTest(unittest.TestCase):
    def test_two_portals_and_unfitted_opposite_path(self):
        got=solve()
        old=json.loads((ROOT/'bindings/panoramas/canteen/check.json').read_text(encoding='utf-8'))
        self.assertEqual(got,old)
        self.assertGreater(got['hypothesized_look_heading_grid_deg'],70)
        self.assertLess(got['hypothesized_look_heading_grid_deg'],80)
        self.assertLess(max(got['held_vertical_error_deg']),1.)
        a,b=(got['conditional_cases']['仙林/一食堂/entrance/'+i] for i in ('01','06'))
        self.assertLess(a['held_path_centre_bearing_error_deg'],b['held_path_centre_bearing_error_deg'])
        self.assertGreater(a['best_possible_visible_mouth_error_deg'],15)
        self.assertGreater(b['best_possible_visible_mouth_error_deg'],45)
        self.assertIsNone(got['position'])
        self.assertIsNone(got['accepted_heading'])

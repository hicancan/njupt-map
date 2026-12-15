import json
import unittest
from src.bindings.panoramas.ground import ROOT
from src.bindings.panoramas.plaza import audit

class GatePlazaChallenge(unittest.TestCase):
    def test_nadir_registered_bollards_do_not_define_plinth_height(self):
        report=audit(ROOT)
        self.assertEqual(report,json.loads((ROOT/'bindings/panoramas/studies/gate-plaza-result.json').read_bytes()))
        self.assertEqual(report['flag_group_count'],1)
        self.assertLess(report['flag_holdout_rms_deg'],.4)
        self.assertLess(report['paving_vs_roof_vanishing_px'],1.5)
        self.assertGreater(max(abs(v['delta_z_m']) for v in report['plinth_height_holdouts']),1.)
        self.assertEqual(report['status'],'not_accepted')

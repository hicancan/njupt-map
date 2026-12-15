import unittest
from src.bindings.panoramas.admin import measure

class AdministrativeAzimuth(unittest.TestCase):
    def test_facades_constrain_direction_not_camera_position(self):
        d=measure()
        self.assertEqual(d['status'],'direction_evidence_only')
        self.assertIsNone(d['camera_xy_m'])
        self.assertIsNone(d['camera_z_m'])
        self.assertAlmostEqual(d['approximate_front_grid_heading_deg'],102.75,delta=.05)
        self.assertAlmostEqual(d['other_lines_heading_deg'],101.48,delta=.05)
        self.assertAlmostEqual(d['delta_px'],9.69,delta=.05)

import copy
import json
from pathlib import Path
import unittest
import numpy as np

from src.bindings.panoramas.air import CampusTerrain
from src.bindings.panoramas.visual import ROOT, basis, cube_ray, solve


class GroundVisualTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=ROOT/'bindings/panoramas'
        cls.terrain=CampusTerrain(ROOT)

    def cfg(self, key):
        return json.loads((self.base/'visual'/f'{key}.json').read_bytes())

    def test_cube_pixels_are_right_down_forward_with_no_flip(self):
        ray=lambda face,p:cube_ray({"face":face,"pixel":p},101)
        for face,xyz in [('f',[0,0,1]),('r',[1,0,0]),('b',[0,0,-1]),('l',[-1,0,0]),
                         ('u',[0,-1,0]),('d',[0,1,0])]:
            np.testing.assert_allclose(ray(face,[50,50]),xyz)
        np.testing.assert_allclose(basis([0,0,0,90,0,0])@ray("f",[50,50]),[1,0,0],atol=1e-8)
        self.assertLess(ray('f',[0,0])[1],0)
        self.assertLess(ray('r',[100,50])[2],0)
        with self.assertRaises(ValueError): ray('l',[101,0])

    def test_heldout_rock_never_changes_recovered_transform(self):
        cfg=self.cfg('xl_gro_nm'); a=solve(cfg,self.terrain)
        self.assertEqual(a['status'],'supported_pose')
        self.assertEqual(a['holdout_independence'],'whole_objects')
        self.assertAlmostEqual(a['eye_height_above_world_grade_m'],1.,delta=.05)
        B=np.asarray(a["cube_rdf_to_enu"])
        np.testing.assert_allclose(B.T@B,np.eye(3),atol=1e-4)
        self.assertAlmostEqual(np.linalg.det(B),1.,delta=.001)
        corrupted=copy.deepcopy(cfg)
        for c in corrupted["controls"]:
            if c["group"]=="rock":c["world_xy_m"][0]+=40.
        b=solve(corrupted,self.terrain)
        self.assertEqual(a['cube_rdf_to_enu'],b['cube_rdf_to_enu'])
        self.assertEqual(a['xy_m'],b['xy_m'])
        self.assertEqual(a['z_m'],b['z_m'])
        self.assertEqual(b['status'],'visual_diagnostic')

    def test_moving_vertical_holdout_cannot_adjust_eye_height(self):
        cfg=self.cfg('xl_gro_nm'); a=solve(cfg,self.terrain)
        v=next(o for o in cfg['surface_height_ties'] if o['role']=='holdout')
        v['pixel'][1]+=160
        b=solve(cfg,self.terrain)
        self.assertEqual(a['z_m'],b['z_m'])
        self.assertEqual(a['xy_m'],b['xy_m'])
        self.assertEqual(b['status'],'visual_diagnostic')

    def test_library_good_fit_is_not_a_useable_camera(self):
        s=solve(self.cfg('xl_gro_tusuguan'),self.terrain)
        self.assertLess(s['fit_angle_deg']['rms'],2.)
        self.assertGreater(s['holdout_angle_deg']['rms'],8.)
        self.assertGreater(s['eye_height_above_world_grade_m'],10.)
        self.assertEqual(s['status'],'visual_diagnostic')

    def test_2d_gate_estimate_has_no_measured_z_or_tilt(self):
        s=solve(self.cfg('xl_gro_nmgc'),self.terrain)
        self.assertIsNone(s['z_m'])
        self.assertIsNone(s['cube_rdf_to_enu'])
        self.assertEqual(s['status'],'visual_diagnostic')

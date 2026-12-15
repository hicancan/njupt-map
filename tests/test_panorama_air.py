import json
from dataclasses import replace
import unittest

import numpy as np

from src.bindings.panoramas.air import (ROOT, CampusTerrain, Control, cerr, fit,
                                       project, solve, sphere_error, wrap)
from src.bindings.panoramas.nadir import _predict, fit_photo_checked, photo_fit


class AerialModelTest(unittest.TestCase):
    def test_exact_and_circular_seam(self):
        # Distinct buildings all around a camera, including observations beyond +180.
        true=np.array([12.,-38.,106.,357.])
        xyz=np.array([[30,110,34],[-84,18,18],[133,-145,27],[-120,-115,21],
                      [28,260,19],[-28,-201,16],[393,45,10],[-316,77,24]])
        controls=[]
        for i,pt in enumerate(xyz):
            a,v=project(true,pt)
            controls.append(Control(str(i),str(i),tuple(pt),a+(360 if i%2 else 0),v,6.))
        out=fit(true[:2],controls)
        np.testing.assert_allclose(out,true,atol=1e-6)
        # An erroneous tour caption cannot overwhelm the seven consistent controls.
        corrupt=list(controls); corrupt[3]=replace(corrupt[3],ath=corrupt[3].ath+100)
        robust=fit(true[:2],corrupt)
        self.assertLess(np.median([cerr(robust,c) for c in controls]),1.6)
        self.assertLess(abs(wrap(robust[3]-true[3])),1.6)
        with self.assertRaises(ValueError): fit(true[:2],[controls[0]]*4)
        self.assertAlmostEqual(sphere_error(179,10,-181,10),0.,places=10)
        self.assertAlmostEqual(sphere_error(80,115,-100,65),0.,places=5)

    def test_nadir_known_pose_and_whole_building_holdout(self):
        true=np.array([-5.,50.,86.,314.])
        uv=np.array([[-.4,.2],[.5,-.7],[.3,.1],[-.5,-.4],[.2,.1],[.5,-.3],
                     [.7,.7],[-.6,.3]])
        z=np.array([2.,3.,7.,8.,1.,4.,6.,8.])
        xyz=np.column_stack([_predict(true,uv,z),z])
        ids=np.array([0]*4+[1]*4)
        fitted,baseline,errors,held,folds=fit_photo_checked(uv,xyz,ids,true+[5,4,6,-8])
        np.testing.assert_allclose(fitted,true,atol=1e-5)
        self.assertLess(max(held),1e-5); self.assertLess(max(errors),1e-5)
        self.assertGreater(np.median(baseline),1.)
        self.assertEqual(folds.shape,(2,4))
        with self.assertRaises(ValueError): photo_fit(np.array([[0,0],[1,1],[2,2]]),xyz[:3],true)

    def test_real_registration_and_source_inventory(self):
        measured=solve()
        old=json.loads((ROOT/'bindings/panoramas/aerial.json').read_text(encoding='utf-8'))
        self.assertEqual(measured['source_sha256'],old['source_sha256'])
        self.assertEqual(measured['geotag_frame'],'BD-09')
        self.assertEqual(len(measured['scenes']),7)
        comparisons=measured['fixed_pin_candidate_loo_error_deg']
        self.assertLess(comparisons['BD-09']['median'], min(comparisons[x]['median']
                        for x in ('WGS84','GCJ-02'))/3)
        for sid,p in measured['scenes'].items():
            np.testing.assert_allclose(p['xy_m'],old['scenes'][sid]['xy_m'],atol=.01)
            self.assertGreater(p['height_agl_m'],0.)
            n=p['control_loo_error_deg']['n']
            self.assertGreaterEqual(n,4)
            self.assertEqual(len({c['id'] for c in p['control_proxies']}), n)
        self.assertEqual(measured['unfitted_peer_error_deg']['n'],33)
        self.assertLess(measured['unfitted_peer_error_deg']['p90'],18.)
        self.assertLess(measured['control_loo_error_deg']['p90'],22.)
        self.assertTrue(measured['scenes']['xl_air_jxlq']['photo_control']['used_for_pose'])

    def test_continuous_datum_matches_authored_world_controls(self):
        from shapely.geometry import shape
        from src.map.authored import load_layers, project_local
        terrain=CampusTerrain()
        for f in load_layers(ROOT,('terrain',))['terrain'][::17]:
            p=f['properties']
            if p['kind'] in ('grade','relief','datum'):
                x,y=project_local(shape(f['geometry']),terrain.origin).coords[0]
                self.assertAlmostEqual(terrain(x,y),p['height_m']-terrain.datum,places=6)

class ObliqueHoldoutTest(unittest.TestCase):
    def test_headings_face_pixels_roundtrip_and_independent_data(self):
        from src.bindings.panoramas.air_holdout import angles,audit,pixel
        for face in 'frbl':
            for xy in [(0,0),(1279,1344),(2455,2477)]:
                a,v=angles(face,*xy,2560)
                np.testing.assert_allclose(pixel(face,a,v,2560),xy,atol=1e-7)
        row=audit()['scenes']['xl_air_dssd']
        self.assertEqual(row['n_features'],5)
        self.assertEqual(row['binding_external_error_deg']['n'],14)
        self.assertLess(row['binding_external_error_deg']['p90'],4.0)
        self.assertLess(row['separate_refit_whole_feature_holdout_deg']['median'],1.5)


class SourceNorthTest(unittest.TestCase):
    def test_declared_north_with_measured_projection_and_free_refit(self):
        from src.bindings.panoramas.air import check_source_index,heading_from_north,grid_bearing_of_true_north
        # Origin close to Xianlin, east of UTM 50's central meridian.
        origin=[681692.108,3554893.117]
        north=grid_bearing_of_true_north([0,0],origin)
        self.assertGreater(north,-1.1); self.assertLess(north,-1.)
        # north is pano frame ath at true north, not heading-in-world. West/negative
        # 83° therefore initialises the pano's forward direction near +82°.
        self.assertAlmostEqual(heading_from_north(-83,[0,0],origin),83+north)
        self.assertAlmostEqual(heading_from_north(360-83,[0,0],origin),83+north)
        idx={'format':'njupt-panorama-source-index/1','source_id':'njupt-panorama',
             'revision':'a'*40,'tour_xml_sha256':'b'*64,'north_deg':{'ok':-83}}
        self.assertEqual(check_source_index(idx,['ok']),{'ok':-83})
        for bad in [None,True,float('nan'),'90']:
            with self.assertRaises(ValueError):
                check_source_index({**idx,'north_deg':{'ok':bad}},['ok'])
        true=np.array([0.,0.,80.,73.]); pts=[[10,120,3],[-130,0,20],[115,-35,15],[-50,-90,10],[100,45,15]]
        cs=[Control(str(i),str(i),tuple(c),*project(true,c),8.) for i,c in enumerate(pts)]
        for fixed in (True,False):
            # A deliberately inaccurate compass seed must not force the orientation.
            result=fit([0,0],cs,fixed=fixed,initial_grid_heading_deg=122.)
            np.testing.assert_allclose(result,true,atol=1e-5)

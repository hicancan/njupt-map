"""Invariants that do not require Blender, video frames or a precompiled twin."""
import json
from pathlib import Path
from hashlib import sha256
import tempfile
import unittest

import numpy as np
from PIL import Image
from shapely.geometry import shape

from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.camera_profile import excluded_material_ids, load as load_camera
from twinview_compile.compare import _project, measure, read_mask, reference_masks

ROOT = Path(__file__).resolve().parents[1]


class RegisteredCameras(unittest.TestCase):
    def test_every_registered_control_round_trips(self):
        cameras = list((ROOT/'bindings/cameras').glob('BV*.json'))
        self.assertGreaterEqual(len(cameras), 12)
        self.assertLessEqual(len(cameras), 20)
        catalog = json.loads((ROOT/'observations/catalog.json').read_bytes())['sources']
        layers = load_layers(ROOT)
        origin = origin_of(layers)
        forms = {f['properties']['id']: f for f in
                 json.loads((ROOT/'map/layers/building_forms.geojson').read_bytes())['features']}
        sources = {c['source']['id'] for f in cameras if (c := json.loads(f.read_bytes()))}
        self.assertEqual(len(sources), 3)
        for f in cameras:
            with self.subTest(file=f.name):
                c = json.loads(f.read_bytes())
                self.assertEqual(c['source']['sha256'], catalog[c['source']['id']]['sha256'])
                ctrl = c['controls']
                self.assertGreaterEqual(len(ctrl), 7)
                for a in ctrl:
                    f = forms[a['form']]
                    geom = project_local(shape(f['geometry']), origin)
                    if geom.geom_type == 'MultiPolygon':
                        geom = geom.geoms[a.get('part_index', 0)]
                    x, y = geom.exterior.coords[a['vertex_index']]
                    self.assertIn(a['height'], ('ground', 'top'))
                    z = f['properties']['top'] if a['height'] == 'top' else 0.
                    np.testing.assert_allclose(a['world_m'], [x,y,z], atol=.00001, rtol=0)
                uv, z = _project(c, np.array([x['world_m'] for x in ctrl]))
                self.assertTrue((z > 0).all())
                err = np.linalg.norm(uv - [x['pixel_xy'] for x in ctrl], axis=1)
                np.testing.assert_allclose(err, [x['error_px'] for x in ctrl], atol=.008)
                self.assertAlmostEqual(np.sqrt(np.mean(err**2)), c['residual_px'], delta=.007)
                self.assertAlmostEqual(np.linalg.norm(c['quaternion']), 1., places=8)
                self.assertEqual((c['width'],c['height']), (1920,1080))
                ref, valid = reference_masks(c)
                self.assertTrue((valid & ref).any())
                self.assertTrue((valid & ~ref).any())
                for key in c.get('additional_regions', {}):
                    extra, window = reference_masks(c, key)
                    self.assertTrue((window & extra).any() and (window & ~extra).any())
                    self.assertFalse((window & valid).any(), 'spot-check must be outside main score')

    def test_symmetric_edges_and_cropped_iou(self):
        a = np.zeros((20, 20), bool)
        a[5:12, 4:10] = True
        b = np.roll(a, 2, axis=1)
        valid = np.ones_like(a)
        self.assertAlmostEqual(measure(a, a, valid)['boundary_mean_px'], 0)
        self.assertAlmostEqual(measure(a, b, valid)['iou'], .5)
        self.assertEqual(measure(a, b, valid)['boundary_mean_px'], measure(b, a, valid)['boundary_mean_px'])
        valid[:, :8] = False
        self.assertAlmostEqual(measure(a, b, valid)['iou'], .5)
        with self.assertRaises(ValueError):
            measure(np.zeros_like(a), np.zeros_like(a), valid)

    def test_strict_resolution_and_mask_type(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp)/'mask.png'
            rgb = np.zeros((7,8,3),dtype=np.uint8)
            rgb[3,4] = [220,130,10]
            Image.fromarray(rgb).save(f)
            with self.assertRaises(ValueError):
                read_mask(f, (8, 7))
            with self.assertRaises(ValueError):
                read_mask(f, (7, 7))
            self.assertEqual(read_mask(f,(8,7),[220,130,10]).sum(),1)

    def test_foreground_excluded_on_both_sides_not_background(self):
        annotation = {
            'buildings': ['round'],
            'positive_polygons': [[[5, 5], [15, 5], [15, 12], [5, 12]]],
            'evaluation_polygons': [[[1, 1], [28, 1], [28, 18], [1, 18]]],
            'ignore_polygons': [[[2, 3], [8, 3], [8, 14], [2, 14]]],
        }
        c = dict(width=30, height=20, silhouette=annotation)
        raw, _ = reference_masks(c)
        predict = raw.copy()
        predict[4:12, 3:6] = True  # A false-positive patch behind an opaque crown.
        predict[8:11, 6:9] = False  # A false negative behind that same crown.
        predict[10:13, 17:21] = True  # Visible reflection/plinth must still count as FP.
        ref, valid = reference_masks(c)
        score = measure(predict, ref, valid)
        self.assertEqual(score['union_px'] - score['intersection_px'], 12)
        extra = np.zeros_like(valid)
        extra[4:7, 11:14] = True
        _, valid_with_extra = reference_masks(c, occlusion=extra)
        self.assertEqual((valid & ~valid_with_extra).sum(), 9)
        with self.assertRaisesRegex(ValueError, 'native camera size'):
            reference_masks(c, occlusion=extra[:-1])

    def test_external_score_set_selected_by_frame_id(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            c, p = d/'frame.json', d/'profile.json'
            c.write_text(json.dumps(dict(width=30, height=20, additional_regions={'old': {}})))
            v = dict(native_size=[30, 20], exclude_materials=['outer-plinth'],
                     frames={'frame': dict(buildings=['round'], evaluation_polygons=[[]])})
            p.write_text(json.dumps(v))
            loaded = load_camera(c, p)
            self.assertNotIn('additional_regions', loaded)
            self.assertEqual(excluded_material_ids(loaded, {'materials': [{'id': 'outer-plinth'}]}), {0})
            with self.assertRaisesRegex(ValueError, 'does not define'):
                excluded_material_ids(loaded, {'materials': [{'id': 'plain'}]})
            v['native_size'] = [60, 40]
            p.write_text(json.dumps(v))
            with self.assertRaisesRegex(ValueError, 'native camera size'):
                load_camera(c, p)
            annotations = d/'frozen.json'
            annotations.write_text(json.dumps(v['frames']))
            profile = {'native_size': [30,20], 'annotations_file': annotations.name,
                       'annotations_sha256': sha256(annotations.read_bytes()).hexdigest()}
            p.write_text(json.dumps(profile))
            self.assertEqual(load_camera(c,p)['silhouette']['buildings'], ['round'])
            annotations.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                load_camera(c,p)

    def test_roundhall_registered_cameras_match_frozen_observations(self):
        p = ROOT/'bindings/cameras/roundhall'
        controls = json.loads((p/'controls.json').read_bytes())
        truth = p/'roundhall-footage-masks.json'
        self.assertEqual(sha256(truth.read_bytes()).hexdigest(),
                         '5df7f9b3bfc7cebb8d769fcae8d7770f9b27f0d395cbc6614393a48df2c3fd69')
        self.assertEqual(len(controls['frames']), 3)
        check = json.loads((p/'registration-metrics.json').read_bytes())['frames']
        ids = [k for k,v in controls['controls'].items() if v['use'] == 'fit']
        self.assertEqual(len(ids), 10)
        self.assertTrue(all(controls['controls'][k]['family']!='diagnostic' for k in ids))
        world = np.array([controls['controls'][k]['world_m'] for k in ids])
        depths = np.ptp(world,axis=0)
        self.assertGreater(depths.min(), 15)
        for name, row in controls['frames'].items():
            with self.subTest(frame=name):
                cam = load_camera(p/f'{name}.json', truth)
                uv, z = _project(cam, world)
                self.assertTrue((z>0).all())
                rms = np.sqrt(np.mean(np.sum((uv-[row['pixels'][k] for k in ids])**2,axis=1)))
                self.assertAlmostEqual(rms,cam['residual_px'],delta=.003)
                self.assertEqual(cam['source_frame_sha256'], row['source_frame_sha256'])
                self.assertGreater(check[name]['leave_anchor_out_rms_px'], cam['residual_px'])
                ref, valid = reference_masks(cam)
                self.assertTrue((ref & valid).any() and ((~ref) & valid).any())
                old = json.loads((p.parent/f'{name}.json').read_bytes())
                self.assertNotEqual(old['position'],cam['position'])
                self.assertEqual(old['source']['sha256'],cam['source']['sha256'])

"""Invariants that do not require Blender, video frames or a precompiled twin."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
from shapely.geometry import shape

from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.compare import _project, measure, read_mask, reference_masks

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
                    geom = _local(shape(f['geometry']), origin)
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

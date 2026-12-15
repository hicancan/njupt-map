"""Checked metadata for additional cameras, independent of packed geometry or video."""
from pathlib import Path
import json
import unittest

import numpy as np
from shapely.geometry import shape
from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.compare import _project

ROOT = Path(__file__).resolve().parents[1]


class CampusCamera(unittest.TestCase):
    def test_north_field_ground_and_image_measurements(self):
        camera = json.loads((ROOT/'bindings/cameras/campus/BV1934y1g7zT-201.json').read_bytes())
        catalog = json.loads((ROOT/'observations/catalog.json').read_bytes())['sources']
        self.assertEqual(camera['source']['sha256'], catalog[camera['source']['id']]['sha256'])
        features = json.loads((ROOT/'map/layers/sports.geojson').read_bytes())['features']
        pitch = next(s for s in features if s['properties']['id'] == camera['map_geometry'])
        turf = project_local(shape(pitch['geometry']), origin_of(load_layers(ROOT)))
        self.assertEqual(len(camera['controls']), 4)
        self.assertEqual(len(camera['holdouts']), 7)
        for point in camera['controls']:
            xy = turf.exterior.coords[point['vertex_index']]
            np.testing.assert_allclose(point['world_m'], [*xy, 0.], rtol=0, atol=1e-5)
        for group, key in [('controls', 'residual_px'), ('holdouts', 'holdout_rms_px')]:
            points = camera[group]
            uv, z = _project(camera, [p['world_m'] for p in points])
            self.assertTrue((z > 0).all())
            measured = np.linalg.norm(uv - [p['pixel_xy'] for p in points], axis=1)
            np.testing.assert_allclose(measured, [p['error_px'] for p in points], atol=.002)
            self.assertAlmostEqual(np.sqrt(np.mean(measured**2)), camera[key], delta=.002)

    def test_library_cross_building_fit_preserves_disagreeing_holdouts(self):
        c = json.loads((ROOT/'bindings/cameras/campus/BV1934y1g7zT-52.json').read_bytes())
        fg = {f['properties']['id']:f for f in json.loads((ROOT/'map/layers/building_forms.geojson').read_bytes())['features']}
        orig = origin_of(load_layers(ROOT))
        self.assertEqual(len(c['controls']), 9)
        self.assertEqual(len(c['holdouts']), 12)
        self.assertFalse(any('/图书馆/' in p['form'] and p['height']=='top' for p in c['controls']))
        for key, name in [('controls','residual_px'),('holdouts','holdout_rms_px')]:
            pts=c[key]
            for point in pts:
                feature=fg[point['form']]
                xy=project_local(shape(feature['geometry']),orig).exterior.coords[point['vertex_index']]
                np.testing.assert_allclose(point['world_m'],[*xy,0 if point['height']=='ground' else feature['properties']['top']],rtol=0,atol=1.e-5)
            uv,z=_project(c,[p['world_m'] for p in pts])
            self.assertTrue((z>0).all())
            e=np.linalg.norm(uv-[p['pixel_xy'] for p in pts],axis=1)
            np.testing.assert_allclose(e,[p['error_px'] for p in pts],atol=.003)
            self.assertAlmostEqual(float(np.sqrt((e**2).mean())),c[name],delta=.003)

    def test_materials_courtyard_uses_real_map_hole_and_keeps_all_holdouts(self):
        camera = json.loads((ROOT/'bindings/cameras/campus/BV1934y1g7zT-144.json').read_bytes())
        source = camera['source']
        catalog = json.loads((ROOT/'observations/catalog.json').read_bytes())['sources']
        self.assertEqual(source['sha256'], catalog[source['id']]['sha256'])
        features = json.loads((ROOT/'map/layers/building_forms.geojson').read_bytes())['features']
        form_id = 'form/仙林/材料科学与工程学院-新大楼/287'
        feature = next(f for f in features if f['properties']['id'] == form_id)
        polygon = project_local(shape(feature['geometry']), origin_of(load_layers(ROOT)))
        rings = [polygon.exterior, *polygon.interiors]
        self.assertEqual(len(camera['controls']), 8)
        self.assertEqual(len(camera['holdouts']), 6)
        self.assertTrue(all(p['ring_index'] == 0 for p in camera['controls']))
        self.assertEqual(sum(p['ring_index'] == 1 for p in camera['holdouts']), 4)
        for group, key in [('controls', 'residual_px'), ('holdouts', 'holdout_rms_px')]:
            pts = camera[group]
            for p in pts:
                self.assertEqual(p['form'], form_id)
                xy = rings[p['ring_index']].coords[p['vertex_index']]
                z = 0. if p['height'] == 'ground' else feature['properties']['top']
                np.testing.assert_allclose(p['world_m'], [*xy, z], rtol=0., atol=1.e-5)
            uv, depth = _project(camera, [p['world_m'] for p in pts])
            self.assertTrue((depth > 0).all())
            e = np.linalg.norm(uv - [p['pixel_xy'] for p in pts], axis=1)
            np.testing.assert_allclose(e, [p['error_px'] for p in pts], atol=.003)
            self.assertAlmostEqual(float(np.sqrt((e**2).mean())), camera[key], delta=.003)

    def test_whole_object_withheld_including_lens(self):
        import importlib.util
        if importlib.util.find_spec('cv2') is None or importlib.util.find_spec('scipy') is None:
            self.skipTest('the optional camera refit dependencies are required')
        modpath = ROOT/'bindings/cameras/campus/check_groups.py'
        spec = importlib.util.spec_from_file_location('campus_groups', modpath)
        group = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(group)
        c = json.loads((modpath.parent/'BV1934y1g7zT-52.json').read_bytes())
        for name, n, rms, bounded in [('dining', 4, 46.427, False),
                                      ('housing', 6, 39.611, False),
                                      ('library', 11, 204.950, True)]:
            r = group.evaluate(c, name)
            self.assertEqual((r['controls'] + r['withheld'], r['withheld']), (21, n))
            self.assertEqual(r['hit_focal_limit'], bounded)
            self.assertAlmostEqual(r['held_rms_px'], rms, delta=.03)

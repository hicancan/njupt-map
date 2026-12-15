"""The actual ground facade clears each mapped entry without moving unrelated bays."""
import runpy
import unittest

from shapely.geometry import shape

from src.map.authored import ROOT, project_local, load_layers, origin_of


class TeachingOneEntrance(unittest.TestCase):
    def test_author_window_footprints_exclude_all_three_entry_points(self):
        verify = ROOT / 'bindings/campus-exterior/teach1-axis/verify.py'
        check = runpy.run_path(str(verify))['entrance_check']
        layers = load_layers(ROOT)
        origin = origin_of(layers)
        entrances, delta = check(layers, lambda f: project_local(shape(f['geometry']), origin))
        self.assertEqual(len(entrances), 3)
        self.assertEqual(delta['removed'], 1)
        self.assertEqual(delta['added'], 0)
        self.assertGreater(delta['unchanged'], 0)
        north = entrances['仙林/教1/entrance/01']
        self.assertGreater(len(north['baseline_windows_across_point']), 0)
        self.assertLess(north['point_to_facade_m'], 1.0)
        self.assertTrue(all(not row['current_windows_across_point'] for row in entrances.values()))

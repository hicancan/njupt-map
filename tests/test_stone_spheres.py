import math
import unittest

import numpy as np

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.stone_spheres import sphere_placements
from src.world.landmarks import read


class StoneSpheres(unittest.TestCase):
    def test_authored_row_respects_paving_routes_and_asset_budget(self):
        layers = load_layers(ROOT, names=("campuses", "surfaces", "ways"))
        origin = origin_of(layers)
        local = lambda g: project_local(g, origin)
        spheres = tuple(sphere_placements(ROOT, layers, local,
                                         read(ROOT/"twin/vocabulary/materials.json")))
        self.assertEqual(3, len(spheres))
        for sphere in spheres:
            with self.subTest(sphere=sphere.key):
                positions = np.asarray(sphere.mesh().positions)
                self.assertEqual((0, sphere.height), (positions[:,2].min(), positions[:,2].max()))
                self.assertLess(len(positions)/3, 200)
                self.assertLess(sphere.half_collision*math.sqrt(2), sphere.radius)
                self.assertEqual("concrete-light", sphere.material)

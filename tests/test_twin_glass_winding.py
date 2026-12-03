"""A renderer that culls back faces must see exterior glass from outside the wall."""
import unittest

import numpy as np

from twinview_compile.components import curtain_wall, window


class ExteriorGlassTests(unittest.TestCase):
    def test_exterior_faces_are_front_facing(self):
        camera = np.array([0., 10., 1.])
        for name, glass in (
            ('casement/ribbon', window(dict(w_m=2, h_m=2, frame_m=.06, reveal_m=.12))['glass']),
            ('curtain wall', curtain_wall(dict(w_m=2, h_m=2, frame_m=.05, grid_m=(1,1)))['glass']),
        ):
            with self.subTest(name=name):
                positions, normals, _, _ = glass.arrays()
                centers = positions.reshape(-1,3,3).mean(axis=1)
                self.assertTrue((normals[:,1] > .999).all())
                self.assertTrue((((camera - centers) * normals[::3]).sum(axis=1) > 0.).all())

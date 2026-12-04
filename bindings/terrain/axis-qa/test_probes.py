"""Small synthetic errors the acceptance tools must distinguish."""
import unittest
import numpy as np
from shapely.geometry import LineString
from scene_probe import points, triangle_height, quantiles

class TestBounds(unittest.TestCase):
 def test_packed_triangle_uses_plane_and_footprint(self):
  t=np.array([[0.,0.,2.],[1.,0.,4.],[0.,1.,8.]])
  self.assertAlmostEqual(triangle_height(t,(.25,.25)),4.)
  self.assertAlmostEqual(triangle_height(t,(0.,1.)),8.)
  self.assertIsNone(triangle_height(t,(1.,1.)))
  self.assertAlmostEqual(triangle_height(t[::-1],(.25,.25)),4.)
  self.assertIsNone(triangle_height(np.array([[0.,0.,0.],[0.,0.,1.],[0.,1.,0.]]),(.0,.2)))
 def test_transects_include_ends_and_use_metres(self):
  a=points(LineString([(0,0),(0,11)]),5);self.assertEqual(len(a),4)
  self.assertEqual([a[0].y,a[-1].y],[0.,11.]);self.assertTrue(max(q.distance(r) for q,r in zip(a,a[1:]))<=5)
 def test_missing_data_is_not_zero_error(self):
  self.assertIsNone(quantiles([]));self.assertEqual(quantiles([-1.,0.,1.])['median'],0.)
if __name__=='__main__':unittest.main()

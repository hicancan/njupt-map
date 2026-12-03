"""Local-space assemblies, measured roof placement and facade size bindings."""
import math
import unittest

from shapely.geometry import Polygon, box

from twinview_compile.building import Built, anchored_roof_equipment, facades
from twinview_compile.teaching_components import roof_pyramids, classroom_doorlight, gallery, vent_grid


class TeachingAssemblies(unittest.TestCase):
    def test_pyramids_have_four_upward_triangles_per_cell(self):
        p=roof_pyramids(dict(w_m=7,d_m=12,h_m=1.4,rows=5,cols=3))
        _,normals,_,_=p['glass'].arrays()
        self.assertEqual(len(p['glass']),60)
        self.assertTrue((normals[:,2] > 0.).all())

    def test_door_glass_faces_outwards(self):
        _,n,_,_=classroom_doorlight(dict(w_m=2.9,h_m=2.75,frame_m=.06))['glass'].arrays()
        self.assertTrue((n[:,1]>.99).all())

    def test_vent_openings_are_individual_outward_quads(self):
        p=vent_grid(dict(w_m=1.45,h_m=1.5,cols=3,rows=3))['recess']
        self.assertEqual(len(p),18)
        self.assertTrue((p.arrays()[1][:,1]>.99).all())

    def test_deck_rail_is_optional_on_ground(self):
        base=dict(w_m=4,d_m=1.75,h_m=3.6,slab_m=.23)
        self.assertFalse(len(gallery(dict(base,rail_m=0))['rail']))
        self.assertGreater(len(gallery(dict(base,rail_m=.95))['rail']),0)

    def test_lower_exposed_roof_and_invalid_overhang(self):
        low=Polygon([(-10,-10),(10,-10),(10,10),(-10,10)], [[(-2,-2),(-2,2),(2,2),(2,-2)]])
        high=box(5,-5,9,5); solids=[(low,0,5),(high,5,9)]
        # The union is symmetric as the upper tower is wholly within the footprint.
        def go(offset, yaw=0):
            out=Built('test')
            anchored_roof_equipment(out,{'roof':{'equipment':[{'c':'unit','offset_m':offset,'yaw_deg':yaw}]}},solids,{'components':{'unit':{'defaults':{'w_m':2,'d_m':1}}}})
            return out.placements[0]
        self.assertEqual(go([-6,0],90).z,5)
        self.assertAlmostEqual(go([-6,0],90).yaw,math.pi/2)
        self.assertEqual(go([7,0]).z,9)
        for xy in ([0,0],[4.8,0],[9.8,5]):
            with self.subTest(xy=xy), self.assertRaises(ValueError):go(xy)

    def test_facade_width_and_height_binding_is_optional(self):
        b=Built('test')
        def go(w,h):
            b.placements.clear()
            f={'where':{'facing':['S']},'bay_m':3.7,'margin_m':.30,'floors':{'all':{'A':[{'c':'x','w_m':w,'h_m':h}]}}}
            facades(b,{'id':'test','facades':[f]},box(0,0,12,8),0,3.8,[(0,3.8)],1,'m',[])
            return b.placements[0].params
        self.assertEqual(go(1.5,1.7),{'w_m':1.5,'h_m':1.7})
        self.assertAlmostEqual(go('bay','storey')['w_m'],3.8)
        self.assertEqual(go('bay','storey')['h_m'],3.8)
        for bad in ('storey',0,-2,True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):go(bad,'storey')

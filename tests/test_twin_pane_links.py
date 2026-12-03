import unittest

import numpy as np
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from twinview_compile.building import quantize
from twinview_compile.components import window
from twinview_compile.glazing import partition_glass
from twinview_compile.room_windows import WindowRooms, aperture_rooms
from twinview_compile.teaching_components import classroom_doorlight


class PaneLinks(unittest.TestCase):
    def setUp(self):
        self.win = dict(w_m=4., h_m=2., frame_m=.05, reveal_m=.10, mullions=[4, 1])
        self.door = dict(w_m=3., h_m=2.7, frame_m=.05)
        self.vocab = {'materials': {'clear': {'emission': 'room'}},
                      'components': {k: {'generator':g,'materials':{'glass':'clear'},'defaults':d}
                                     for k,g,d in [('w','window',self.win),('d','classroom_doorlight',self.door)]}}

    def pick(self, component, rooms, cores=(), level=1):
        windows = WindowRooms([(n, 'C/B/1', r) for n,r in rooms],
                              {'C/B/1': box(0,0,10,10)}, {'C/B/1': cores})
        return aperture_rooms(windows,'C/B',level,-.5,5,-1.,0.,component,{},self.vocab,quantize)

    def test_shared_ribbon_only_assigns_drawn_columns(self):
        rooms=[('left',box(.1,0,8,5)),('right',box(.1,5,8,10))]
        self.assertEqual(self.pick('w',rooms),(None,('left','left','right','right')))
        self.assertEqual(self.pick('w',rooms,level=2),(None,None))
        self.assertEqual(self.pick('w',rooms[:1],[box(.05,5,8,10)]),(None,('left','left',None,None)))
        self.assertEqual(self.pick('w',[('A',box(.1,0,8,10))]),('A',None))

    def test_door_vision_panel_and_strip_are_independent(self):
        rooms=[('left',box(.1,0,8,4.4)),('right',box(.1,4.4,8,10))]
        self.assertEqual(self.pick('d',rooms),(None,('left','right')))
        self.assertEqual(self.pick('d',rooms[:1]),(None,('left',None)))
        self.assertEqual(self.pick('d',[('hall',box(2.,0,8,10))]),(None,None))

    def test_same_surface_shading_and_orientation(self):
        def face(part):
            xyz,n,uv,ao=part.arrays()
            for i in range(0,len(xyz),3):
                yield Polygon([(x,z) for x,_,z in xyz[i:i+3]])
        for generator, dims, func in [('window',self.win,window),('classroom_doorlight',self.door,classroom_doorlight)]:
            whole=func(dims)['glass']; parts=partition_glass(generator,dims,whole)
            source=unary_union(list(face(whole)))
            pieces=[g for p in parts for g in face(p)]
            self.assertLess(source.symmetric_difference(unary_union(pieces)).area,1e-9)
            self.assertAlmostEqual(sum(p.area for p in pieces),source.area)
            for part in parts:
                xyz,n,uv,ao=part.arrays()
                np.testing.assert_allclose(n,np.tile([0,1,0],(len(n),1)),atol=1e-9)
                np.testing.assert_allclose(uv,xyz[:,[0,2]])
                if generator=='window':
                    np.testing.assert_allclose(ao,.7+.2*(xyz[:,2]-.05)/1.9)
                else:
                    self.assertTrue(set(part.positions)<=set(whole.positions))

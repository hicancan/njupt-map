import unittest

from shapely.geometry import Polygon, box

from src.world.facilities import paint_cells
from src.world.grid import Grid


class FacilityRasterTest(unittest.TestCase):
    def test_axes_and_grid_limits(self):
        grid = Grid(-3, -2, 3, 2)
        self.assertEqual(list(paint_cells(box(-2, -1, -1.5, -.75), grid)), [(-2,-1,3)])
        self.assertEqual(list(paint_cells(box(-4,-3,-3,-2),grid)),[])
        self.assertEqual(list(paint_cells(box(-3.1,-2.1,-2.8,-1.8),grid)),[(-3,-2,1)])
        self.assertEqual(list(paint_cells(box(-2, -1, -1.75, 0), grid)), [(-2,-1,0x1111)])

    def test_unpainted_holes(self):
        full=box(0,0,1,1)
        shape=Polygon(full.exterior.coords,[box(.25,.25,.75,.75).exterior.coords])
        self.assertEqual(list(paint_cells(shape, Grid(0,0,1,1))),[(0,0,0xf99f)])

"""The witnessed inlay stays on the one authored patch and has disjoint roles."""
import json
import unittest

from shapely.geometry import Point, shape
from shapely.ops import unary_union

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.paving_inlays import panel


class PavingInlayTest(unittest.TestCase):
    def test_wenyuan_stays_on_one_existing_panel(self):
        rows=json.loads((ROOT/'twin/landscape/paving-inlays.json').read_text())
        self.assertEqual(rows['format'],'map-paving-inlay/1')
        layers=load_layers(ROOT,names=('campuses','places','surfaces','greens','waters','buildings'))
        origin=origin_of(layers)
        local=lambda g:project_local(g,origin)
        mats=json.loads((ROOT/'twin/vocabulary/materials.json').read_text())
        spec,=rows['panels']
        out=panel(spec,layers=layers,local=local,materials=mats)
        mats2=['paving-grey','paving-warm-stone','paving-blue-grey-stone']
        self.assertEqual([m for m,_ in out.faces],mats2)
        host=next(local(shape(f['geometry'])) for f in layers['surfaces']
                  if f['properties']['id']==out.surface)
        self.assertTrue(host.covers(out.footprint))
        self.assertLess(out.footprint.area,45)
        self.assertGreater(out.footprint.area,10)
        self.assertAlmostEqual(unary_union([g for _,g in out.faces]).symmetric_difference(out.footprint).area,
                               0.0,places=8)
        for i,(_,a) in enumerate(out.faces):
            for _,b in out.faces[i+1:]:
                self.assertAlmostEqual(a.intersection(b).area,0,places=8)
        for layer in ('greens','waters','buildings'):
            for f in layers[layer]:
                if f['geometry']:
                    self.assertEqual(local(shape(f['geometry'])).intersection(out.footprint).area,0)
        point=Point(60.351,-880.372)
        self.assertTrue(out.footprint.covers(point))
        self.assertTrue(out.faces[-1][1].covers(point))
        self.assertNotEqual(mats['paving-warm-stone']['base_color'],mats['lacquer-vermilion']['base_color'])
        with self.assertRaises(ValueError):
            panel(dict(spec,offset_east_north_m=[400,-72]),
                  layers=layers,local=local,materials=mats)


if __name__ == "__main__":
    unittest.main()

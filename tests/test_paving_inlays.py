"""The witnessed inlay stays on the one authored patch and has disjoint roles."""
import json
import unittest

import numpy as np
from shapely import union_all
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import unary_union

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.paving_inlays import Panel, panel
from src.world.landmarks import packed_inlay


class PavingInlayTest(unittest.TestCase):
    def test_wenyuan_stays_on_one_existing_panel(self):
        rows=json.loads((ROOT/'twin/landscape/paving-inlays.json').read_text())
        self.assertEqual(rows['format'],'map-paving-inlay/1')
        layers=load_layers(ROOT,names=('campuses','places','surfaces','greens','waters','buildings'))
        origin=origin_of(layers)
        local=lambda g:project_local(g,origin)
        mats=json.loads((ROOT/'twin/vocabulary/materials.json').read_text())
        spec, = [p for p in rows['panels'] if p['id'] == '仙林/文苑路口/旗杆前石带']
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


    def test_packed_stone_is_skin_only_and_checks_edge_cells(self):
        body = box(.9, .9, 2.1, 1.6)
        band = box(1.1, .95, 1.8, 1.17)
        cross = box(1.4, .95, 1.6, 1.17)
        src = Panel("case", "existing-stone", body, (
            ("paving-grey", body.difference(band)),
            ("warm", band.difference(cross)), ("cold", cross)))
        seen = []
        def gravel(x, z, level):
            seen.append((x, z, level))
            return True
        data = packed_inlay(src, -17, gravel)
        self.assertEqual(set(seen), {(x, z, -17) for x in range(3) for z in range(2)})
        self.assertEqual([m for m, _ in data], ["warm", "cold"])
        for (_, xyz), (_, geom) in zip(data, src.faces[1:], strict=True):
            np.testing.assert_array_equal(xyz[:, 2], .008)
            actual = union_all([Polygon(t[:, :2]) for t in xyz.reshape(-1, 3, 3)])
            self.assertAlmostEqual(actual.symmetric_difference(geom).area, 0, places=8)
        with self.assertRaisesRegex(ValueError, "dry packed stone"):
            packed_inlay(src, -17, lambda x,z,_: (x,z) != (2,0))


if __name__ == "__main__":
    unittest.main()

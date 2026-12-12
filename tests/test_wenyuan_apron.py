"""Verify that the two observed fields stay within dry, shared ground."""
import json
import runpy
import unittest

import numpy as np
from shapely.geometry import shape
from shapely.ops import unary_union
from twinview_compile.ground import surfaces as twin_surfaces

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.columns import LAYERS, surfaces as world_surfaces
from src.world.format import SURFACES
from src.world.grid import Grid

WITNESS = ROOT / "experiments/appearance/wenyuan-apron.py"
RECIPE = runpy.run_path(str(WITNESS))


class WenyuanApronTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layers = load_layers(ROOT, names=LAYERS)
        cls.origin = origin_of(cls.layers)
        cls.fields = {f["properties"]["id"]: f for f in cls.layers["surfaces"]
                      if f["properties"]["id"] in RECIPE["FIELDS"]}
        cls.area = unary_union([cls.local(f) for f in cls.fields.values()])
        cls.rules = json.loads((ROOT / "twin/landscape/ground.json").read_bytes())

    @classmethod
    def local(cls, feature):
        return project_local(shape(feature["geometry"]), cls.origin)

    def test_pinned_geometry_is_reproducible(self):
        self.assertEqual(list(self.fields.values()), list(RECIPE["apron"](ROOT)))
        pool, apron = [self.local(f) for f in self.fields.values()]
        self.assertEqual((len(pool.geoms), len(apron.geoms)), (2, 3))
        # One pair of the independently observed fields meets at a continuous
        # slab corner. The common material is dissolved by the ground reader.
        self.assertEqual(len(self.area.geoms), 4)
        self.assertLess(pool.intersection(apron).area, 1.0)
        self.assertTrue(self.area.is_valid)
        self.assertTrue(self.local(self.layers["campuses"][0]).covers(self.area))

    def test_not_green_wet_sports_or_building(self):
        for key in ("greens", "waters", "sports", "buildings", "building_forms"):
            for feature in self.layers[key]:
                if not feature["geometry"]:
                    continue
                self.assertEqual(self.local(feature).intersection(self.area).area, 0.0,
                                 feature["properties"]["id"])

    def test_both_existing_readers_pick_paving_without_a_renderer_override(self):
        layers = self.layers | {"surfaces": list(self.fields.values())}
        twin = twin_surfaces(layers, lambda g: project_local(g, self.origin), self.rules,
                             self.area.envelope, separate_owners=True)
        authored = unary_union([geom for material, geom, _ in twin if material == "paving-grey"])
        self.assertTrue(authored.covers(self.area))

        grid = Grid.around(self.area.envelope)
        levels = {f["properties"]["id"]: 0 for f in self.layers["waters"]}
        baseline, old_water = world_surfaces(ROOT, layers | {"surfaces": []}, grid, self.local,
                                             np.zeros(grid.shape), levels)
        candidate, new_water = world_surfaces(ROOT, layers, grid, self.local,
                                              np.zeros(grid.shape), levels)
        changed = baseline != candidate
        self.assertGreater(np.count_nonzero(changed), 450)
        self.assertTrue(np.array_equal(old_water, new_water))
        self.assertTrue(changed.any())
        self.assertTrue(np.all(grid.mask(self.area)[changed]))
        self.assertTrue(np.all(baseline[changed] == SURFACES.index("grass")))
        self.assertTrue(np.all(candidate[changed] == SURFACES.index("paving")))


if __name__ == "__main__":
    unittest.main()

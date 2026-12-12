"""Provenance and shape guards for the shop material mask (no GLB or WebGL)."""
import json
from types import SimpleNamespace
import unittest

from shapely.geometry import Polygon, shape

from context import LAND, ROOT, shop_apron
from src.map.authored import load_layers, origin_of, project_local


class ShopApron(unittest.TestCase):
    def setUp(self):
        layers = load_layers(ROOT, names=("campuses", "surfaces"))
        origin = origin_of(layers)
        row, = json.loads((LAND / "shopfronts.json").read_bytes())["rows"]
        self.feature, = [f for f in layers["surfaces"] if f["properties"]["id"] == row["apron"]]

        def lookup(layer, key):
            self.assertEqual((layer, key), ("surfaces", "仙林/surfaces/003"))
            return self.feature

        self.scene = SimpleNamespace(
            row=row, lookup=lookup,
            polygon=lambda f: project_local(shape(f["geometry"]), origin),
            materials=json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes()))

    def test_direct_projected_exterior_and_vocabulary(self):
        mask = shop_apron(self.scene)
        self.assertEqual(mask["source_id"], self.scene.row["apron"])
        self.assertEqual(mask["material_id"], "paving-grey")
        self.assertEqual(mask["pattern"], self.scene.materials["paving-grey"]["pattern"])
        original = self.scene.polygon(self.feature)
        self.assertEqual(len(mask["ring_en"]), len(original.exterior.coords)-1)
        self.assertLess(original.hausdorff_distance(Polygon(mask["ring_en"])), 1e-6)

    def test_never_expand_a_missing_or_invalid_mask(self):
        self.feature["geometry"] = None
        with self.assertRaisesRegex(ValueError, "missing shop apron geometry"):
            shop_apron(self.scene)
        self.feature["geometry"] = {"type": "Polygon", "coordinates": []}
        with self.assertRaisesRegex(ValueError, "one simple shop apron"):
            shop_apron(self.scene)


if __name__ == "__main__":
    unittest.main()

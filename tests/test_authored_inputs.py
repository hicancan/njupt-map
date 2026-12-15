import json
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import LineString, Point

from src.map.authored import LAYER_NAMES, load_layers, origin_of, project_local


class AuthoredInputsTest(unittest.TestCase):
    def test_project_local_uses_the_existing_utm_frame(self):
        point = Point(118.93, 32.11)
        projected = project_local(point, [0, 0])
        self.assertGreater(projected.x, 680_000)
        self.assertGreater(projected.y, 3_500_000)
        self.assertEqual(project_local(point, [projected.x - 11, projected.y + 7]).coords[0], (11, -7))
        line = project_local(LineString([point, Point(118.931, 32.11)]), [projected.x, projected.y])
        self.assertEqual(line.coords[0], (0, 0))
        self.assertGreater(line.coords[1][0], 90)

    def test_selecting_layers_keeps_default_payload_and_order(self):
        default = load_layers()
        self.assertEqual(tuple(default), LAYER_NAMES)
        subset = load_layers(names=("campuses", "building_forms", "terrain", "structure_openings"))
        self.assertEqual(tuple(subset), ("campuses", "building_forms", "terrain", "structure_openings"))
        self.assertEqual(subset["campuses"], default["campuses"])
        self.assertEqual(origin_of(subset), origin_of(default))
        for name, records in subset.items():
            self.assertTrue(records, name)
            ids = [record["properties"]["id"] for record in records]
            self.assertEqual(ids, sorted(ids))

    def test_only_requested_files_are_required_and_missing_is_not_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            layers = Path(tmp) / "map/layers"
            layers.mkdir(parents=True)
            collection = {"type": "FeatureCollection", "features": [
                {"properties": {"id": "B"}}, {"properties": {"id": "A"}},
            ]}
            (layers / "terrain.geojson").write_text(json.dumps(collection), encoding="utf-8")
            self.assertEqual([v["properties"]["id"] for v in load_layers(tmp, names=("terrain",))["terrain"]],
                             ["A", "B"])
            with self.assertRaises(FileNotFoundError):
                load_layers(tmp, names=("building_forms",))

    def test_unknown_layer_cannot_resolve_outside_the_layer_set(self):
        with self.assertRaisesRegex(ValueError, "Unknown authored layer"):
            load_layers(names=("../terrain",))


if __name__ == "__main__":
    unittest.main()

"""Independent checks of material provenance, visual semantics and generation determinism."""
import json
import tempfile
from io import BytesIO
import unittest
from pathlib import Path

from PIL import Image

from src.world.materials import KINDS, TILE_SIZE, appearance, contact_sheet, read, tile, tile_png, write_materials

ROOT = Path(__file__).resolve().parents[1]


class WorldMaterials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = [read(path) for path in (ROOT / "twin/buildings").glob("*.json")]
        cls.ids = [""] + sorted(book["id"] for book in cls.books)
        cls.bindings, cls.vocab = appearance(ROOT, cls.ids)

    def test_every_binding_has_source_provenance(self):
        profiles = read(ROOT / "twin/buildings/_profiles/residences.json")
        for book in self.books:
            binds = self.bindings["buildings"][book["id"]]
            self.assertEqual(binds["wall"], book["wall"] if "wall" in book else
                             profiles[book["residence_profile"]]["wall"])
            self.assertEqual(binds["roof"], book["roof"]["material"] if "roof" in book else
                             profiles[book["residence_profile"]]["roof_material"])
        with self.assertRaises(KeyError):
            appearance(ROOT, ["unknown-building"])

    def test_ground_rules_and_registered_finishes(self):
        g = read(ROOT / "twin/landscape/ground.json")
        want = {"grass": g["layers"]["campuses"], "green": g["layers"]["greens"],
                "paving": g["layers"]["surfaces"], "concrete": g["layers"]["sports"],
                "steps": g["ways"]["steps"]["material"], "asphalt": g["ways"]["residential"]["material"],
                "path": g["ways"]["footway"]["material"], "water": g["layers"]["waters"]}
        self.assertEqual(self.bindings["ground"], want)
        # Sharing a finish may not erase semantic categories in actual mapblocks.
        self.assertEqual(len(want), len(set(self.bindings["surface_nodes"].values())))
        self.assertEqual(set(self.bindings["materials"]), set(self.vocab))

    def test_masonry_responds_to_authored_scale_and_joint_colour(self):
        spec = self.vocab["tile-white"]
        original = tile("sample", spec).tobytes()
        for field, replacement in (("size_m", [.5, .5]), ("joint_color", "#000000"), ("joint_m", .02)):
            with self.subTest(field=field):
                changed = dict(spec, pattern=dict(spec["pattern"], **{field: replacement}))
                self.assertNotEqual(original, tile("sample", changed).tobytes())
        with self.assertRaises(ValueError):
            tile("sample", dict(spec, pattern={"kind": "not-supported"}))

    def test_indexed_transparency_and_true_color_fallback(self):
        image = Image.new("RGBA", (64, 64))
        color = ((50, 70, 100, 0), (50, 70, 100, 128), (50, 70, 100, 255))
        for y in range(64):
            for x in range(64):
                image.putpixel((x, y), color[(x*y+x+y) % 3])
        with Image.open(BytesIO(tile_png(image))) as packed:
            self.assertEqual(packed.mode, "P")
            self.assertEqual(packed.convert("RGBA").tobytes(), image.tobytes())
        for y in range(64):
            for x in range(64):
                image.putpixel((x, y), (x, y, 30, 255))
        with Image.open(BytesIO(tile_png(image))) as packed:
            self.assertEqual(packed.mode, "RGBA")
            self.assertEqual(packed.tobytes(), image.tobytes())

    def test_pixels_and_assets_are_reproducible(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            a, b = Path(a), Path(b)
            write_materials(ROOT, a, self.ids)
            write_materials(ROOT, b, reversed(self.ids))
            self.assertEqual((a / "materials.json").read_bytes(), (b / "materials.json").read_bytes())
            self.assertEqual(set(KINDS), {s["pattern"]["kind"] for s in self.vocab.values()})
            for key, entry in self.bindings["materials"].items():
                with self.subTest(material=key):
                    pa, pb = (d / "textures" / entry["texture"] for d in (a, b))
                    self.assertEqual(pa.read_bytes(), pb.read_bytes())
                    with Image.open(pa) as img:
                        self.assertEqual(img.size, (TILE_SIZE, TILE_SIZE))
                        self.assertGreater(len(img.convert("RGB").getcolors(TILE_SIZE**2)), 1)
                        reference = tile(key, self.vocab[key]).convert("RGBA")
                        self.assertEqual(img.convert("RGBA").tobytes(), reference.tobytes())
            contact_sheet(a, a / "sheet.png")
            with Image.open(a / "sheet.png") as img:
                self.assertGreater(img.width * img.height, 500000)


if __name__ == "__main__":
    unittest.main()

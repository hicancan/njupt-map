"""A public library build uses mounted vector signs, not traced media or installed fonts."""
import json
import math
from pathlib import Path
import unittest

from twinview_compile.lettering import load

ROOT = Path(__file__).resolve().parents[1]
VOCAB = ROOT / "twin/vocabulary"


class LibrarySignTest(unittest.TestCase):
    def test_readable_open_geometry_has_the_measured_mount_envelope(self):
        signs = load(VOCAB/"glyphs",json.loads((VOCAB/"materials.json").read_bytes()))
        spec = json.loads((ROOT/"twin/buildings/图书馆.json").read_bytes())["terraced_atrium"]
        expected = [("crown_sign","图书馆",16.2,2.75,.16), ("canopy_sign","LIBRARY",5.1,.82,.10)]
        for slot,text,width,height,depth in expected:
            id_ = spec[slot]
            data = json.loads((VOCAB/"glyphs"/(id_+".json")).read_bytes())
            self.assertEqual(text, "".join(x["character"] for x in data["glyphs"]))
            self.assertEqual(len(data["glyphs"]), len(text))
            self.assertTrue(math.isclose(signs[id_].width_m, width, abs_tol=1e-5))
            self.assertEqual((height,depth), (signs[id_].height_m, signs[id_].depth_m))
            self.assertTrue(any(len(g.interiors) for g in signs[id_].ink.geoms))
            self.assertEqual("sport-roof-alloy",signs[id_].material)

"""Exercise the actual rib and pane author against the surveyed stair datum."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

from shapely.geometry import shape
from src.map.authored import load_layers, origin_of, project_local
from entries import resolve_entries

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "authors"))
from library_west_canopy import FINISHES, build_canopy


class WestGlass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        layers = load_layers(names=("campuses", "building_forms"))
        origin = origin_of(layers)
        scene = SimpleNamespace(hosts={"library-sw": "仙林/图书馆"}, layers=layers,
                                polygon=lambda f: project_local(shape(f["geometry"]), origin))
        cls.entry, = resolve_entries(scene)
        forms = {}
        for f in layers["building_forms"]:
            p = f["properties"]
            if p["id"] in {f"form/仙林/图书馆/{n}" for n in (45, 59, 62)}:
                ring = [(round(x, 6), round(y, 6), 0) for x, y in scene.polygon(f).exterior.coords]
                forms[p["id"]] = dict(footprint_enu=[ring], base_m=p["base"], top_m=p["top"])
        cls.spec = {"forms": forms}

    @staticmethod
    def parts(spec):
        boxes = []
        build_canopy(SimpleNamespace(box=lambda *args: boxes.append(args)), spec)
        return boxes

    def test_clear_full_landing_and_project_to_authored_lip(self):
        spec = deepcopy(self.spec)
        parts = self.parts(spec)
        self.assertEqual(spec, self.spec)
        self.assertEqual(parts, self.parts(spec))
        self.assertEqual({p[0] for p in parts}, set(FINISHES))
        for _, x, y, z, X, Y, Z in parts:
            self.assertTrue(x < X and self.entry.left < y < Y < self.entry.right and z < Z)
            self.assertLessEqual(Z, 10.2)
        panes = [p for p in parts if p[0] == "canopy-glass"]
        ribs = [p for p in parts if p[0] == "canopy-steel" and p[3] == 9.8]
        self.assertEqual(len(panes), 3*11)
        self.assertEqual(len(ribs), 12)
        self.assertAlmostEqual(min(p[3] for p in parts)-self.entry.floor, 4.58)
        self.assertAlmostEqual(min(p[3] for p in panes)-self.entry.floor, 4.906)
        self.assertAlmostEqual(self.entry.upper-min(p[1] for p in panes), 5.999931, places=6)
        for p in ribs:
            self.assertAlmostEqual(p[4], self.entry.upper, places=6)
        self.assertTrue(0 < FINISHES["canopy-glass"]["opacity"] < 1)
        self.assertNotIn("opacity", FINISHES["canopy-steel"])

    def test_reject_solid_proxy_or_low_soffit(self):
        spec = deepcopy(self.spec)
        spec["forms"]["form/仙林/图书馆/45"]["top_m"] = 7.5
        cap = spec["forms"]["form/仙林/图书馆/62"]
        cap.update(base_m=7.5, top_m=7.9)
        with self.assertRaisesRegex(ValueError, "headroom"):
            self.parts(spec)

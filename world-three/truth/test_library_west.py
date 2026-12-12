"""Exercise the Blender-independent west front on the actual map rings."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

from shapely.geometry import Polygon, shape
from src.map.authored import ROOT, load_layers, origin_of, project_local

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "authors"))
from library_west import build_west
from library_west_canopy import build_canopy


def bounds(form):
    x, y, _ = zip(*form["footprint_enu"][0])
    return min(x), min(y), max(x), max(y)


class LibraryWest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        record = json.loads((ROOT / "twin/buildings/图书馆.json").read_bytes())
        p = record["terraced_atrium"]
        entry, = (r for r in json.loads((ROOT / "map/terrain-grade.json").read_bytes())["entry_transitions"]
                  if r["id"] == p["entry_transition"])
        layers = load_layers(names=("campuses", "buildings", "building_forms"))
        origin = origin_of(layers)
        host, = (f["properties"] for f in layers["buildings"] if f["properties"]["id"] == record["id"])
        forms = {}
        for f in layers["building_forms"]:
            v = f["properties"]
            if v["building"] == host["id"] and v["id"] not in entry["replace_forms"]:
                poly = project_local(shape(f["geometry"]), origin)
                ring = [[round(x, 6), round(y, 6), 0] for x, y in list(poly.exterior.coords)[:-1]]
                forms[v["id"]] = dict(footprint_enu=[ring], base_m=v["base"] or 0, top_m=v["top"])
        spec = dict(forms=forms, building=host, corner=json.loads(
            (ROOT / "twin/landscape/corner-shades/library-southwest.json").read_bytes()))
        cls.boxes, cls.shells, cls.canopy = [], [], []
        cls.forms = forms
        fabric = SimpleNamespace(box=lambda *b: cls.boxes.append(b), shell=lambda f, _: cls.shells.append(f))
        build_west(fabric, spec, lambda n: forms[f"form/{host['id']}/{n}"], bounds, record, entry)
        build_canopy(SimpleNamespace(box=lambda *b: cls.canopy.append(b)), spec)
        cls.glass = bounds(forms[p["atrium"]])

    def test_upper_crown_has_a_real_opening(self):
        gx, a, _, b = self.glass
        mid = (a+b)/2
        for f in self.shells:
            self.assertTrue(Polygon(f["footprint_enu"][0]).is_valid)
            x, y, _, Y = bounds(f)
            self.assertFalse(x < gx and y < mid < Y)
        bars = [q for q in self.boxes if q[0] == "stone-dark-grey" and q[2] == a and q[5] == b]
        self.assertEqual(len(bars), 12)
        upper = [q for q in self.boxes if q[0] == "tile-white" and q[3] > 22 and q[5]-q[2] > 2
                 and q[2] > a and q[5] < b]
        self.assertEqual(len(upper), 3)
        self.assertTrue(all(v[4] == bars[0][1] for v in upper))

    def test_both_wings_and_stepped_ribbons(self):
        for n in (47, 50, 64, 67):
            self.assertIn(self.forms[f"form/仙林/图书馆/{n}"], self.shells)
        mid = (self.glass[1]+self.glass[3])/2
        for side in (-1, 1):
            runs = [q for q in self.boxes if q[0] == "glass-dark" and q[5]-q[2] > 8
                    and q[3] > 15 and side*(q[2]-mid) > 0]
            self.assertEqual(len(runs), 2)
            self.assertGreater(abs(runs[0][1]-runs[1][1]), 10)
        self.assertTrue(all(x < X and y < Y and z < Z for _, x, y, z, X, Y, Z in self.boxes))

    def test_seven_lower_markers_bear_on_canopy_steel(self):
        lip, = (p for p in self.canopy if p[0] == "canopy-steel" and p[6] == max(q[6] for q in self.canopy))
        lower = [p for p in self.boxes if p[0] == "tile-white" and p[3] == lip[6]]
        self.assertEqual(len(lower), 7)
        for _, x, y, _, X, Y, _ in lower:
            self.assertTrue(x <= lip[1] < lip[4] <= X and lip[2] < y < Y < lip[5])

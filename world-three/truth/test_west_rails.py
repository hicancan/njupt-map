"""Both library guards are outside the support and end at the stone jambs."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

from shapely.geometry import Point, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from compile import entry_lips_enu
from entries import resolve_entries

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "authors"))
from library_west_rails import build_guards, FINISHES


class WestGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        record = json.loads((ROOT / "twin/buildings/图书馆.json").read_bytes())
        profile = cls.profile = record["terraced_atrium"]
        rows = json.loads((ROOT / "map/terrain-grade.json").read_bytes())["entry_transitions"]
        cls.row, = (r for r in rows if r["id"] == profile["entry_transition"])
        layers = load_layers(names=("campuses", "building_forms"))
        origin = origin_of(layers)
        scene = SimpleNamespace(hosts={"library-sw": record["id"]}, layers=layers,
                                polygon=lambda f: project_local(shape(f["geometry"]), origin))
        cls.entry, = resolve_entries(scene)
        crown, = (f for f in layers["building_forms"] if f["properties"]["id"] == profile["crown"])
        cls.jamb = scene.polygon(crown)
        ring = [(x, y, 0) for x, y in list(cls.jamb.exterior.coords)[:-1]]
        cls.seat = -15.5
        cls.spec = dict(forms={profile["crown"]: dict(footprint_enu=[ring])},
                        entry_lips_enu={cls.entry.id: entry_lips_enu(cls.entry, cls.seat)})

    def parts(self, spec):
        xyz, faces, boxes = [], [], []
        fabric = SimpleNamespace(ground=self.seat, xyz=xyz, box=lambda *v: boxes.append(v),
                                 _face=lambda m, ids: faces.append((m, [xyz[i] for i in ids])))
        build_guards(fabric, spec, self.profile, self.row)
        return boxes, faces

    def test_cheek_mounts_and_clear_treads(self):
        e = self.entry
        spec = deepcopy(self.spec)
        boxes, faces = self.parts(spec)
        self.assertEqual(spec, self.spec)
        self.assertEqual((boxes, faces), self.parts(spec))
        for _, x, y, z, X, Y, Z in boxes:
            self.assertTrue(x < X and y < Y and z < Z)
            self.assertTrue(Y <= e.left+1e-6 or y >= e.right-1e-6)
        for _, vertices in faces:
            ys = [p[1] for p in vertices]
            self.assertTrue(max(ys) < e.left or min(ys) > e.right)
        for edge in (e.left, e.right):
            anchors = [b for b in boxes if min(abs(edge-b[2]), abs(edge-b[5])) < 1e-6]
            self.assertEqual(len(anchors), 12)
            for i, (_, x, _, z, X, _, Z) in enumerate(anchors):
                start = e.toe+3*i*e.run
                self.assertTrue(start < x < X < start+e.run)
                self.assertTrue(3*i*e.rise < z < Z < (3*i+1)*e.rise)

    def test_two_inclined_caps_meet_jamb_before_landing(self):
        e = self.entry
        _, faces = self.parts(self.spec)
        ends = [v for m, v in faces if m == "rail-satin" and len(v) == 8]
        self.assertEqual(len(ends), 4)
        for i, edge in enumerate((e.left, e.right)):
            lo, hi = ends[2*i:2*i+2]
            x, y = hi[0][0], sum(p[1] for p in hi)/8
            self.assertAlmostEqual(lo[0][0], e.toe, places=6)
            self.assertAlmostEqual(self.jamb.boundary.distance(Point(x, y)), 0, places=6)
            # A plumb cut across the slightly skew jamb leaves <5 µm
            # variation across the entire handrail section.
            for px, py, _ in hi:
                self.assertLess(self.jamb.boundary.distance(Point(px, py)), 5e-6)
            self.assertLess(x, e.upper-e.landing)
            self.assertAlmostEqual(abs(sum(p[1] for p in lo)/8-edge), .045, places=6)
            rise = sum(p[2] for p in hi)/8 - sum(p[2] for p in lo)/8
            self.assertAlmostEqual(rise/(x-lo[0][0]), e.rise/e.run, places=6)
        self.assertEqual(sum(m == "rail-glass" for m, _ in faces), 24*6)
        self.assertTrue(0 < FINISHES["rail-glass"]["opacity"] < 1)

    def test_missing_or_moved_lip_fails_closed(self):
        for offset in (0, .08):
            spec = deepcopy(self.spec)
            lips = spec["entry_lips_enu"][self.entry.id]
            if offset:
                lips[7][1][2] += offset
            else:
                lips.pop()
            with self.assertRaisesRegex(ValueError, "stair"):
                self.parts(spec)

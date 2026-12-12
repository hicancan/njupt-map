"""Gate release checks are geometry tests, not a walkthrough or pose signoff."""
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless
import tempfile

import numpy as np
from shapely.geometry import Point, Polygon, shape
from shapely import STRtree

from south_gate import GATE, HALL, OPENING, build


@skipUnless(os.getenv("GATE_PACK") and os.getenv("GATE_PROFILE"), "set pinned Gate fixtures")
class SouthGate(TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            build(Path(os.environ["GATE_PACK"]), Path(os.environ["GATE_PROFILE"]), out)
            cls.result = {k: json.loads((out/(k+".json")).read_bytes())
                          for k in ("author", "collision", "context", "camera")}

    def test_separate_low_gate_and_high_portal(self):
        g = self.result["author"]["groups"]
        low = [p for k in (GATE+"/西门房", GATE+"/水幕墙") for a in g[k] for p in a["positions"]]
        beam = [p for a in g["form/"+HALL+"/南门门廊板"] for p in a["positions"]]
        self.assertGreater(min(p[1] for p in beam)-max(p[1] for p in low), 65)
        self.assertGreater(min(p[2] for p in beam)-max(p[2] for p in low), 6)

    def test_pool_dry_tin_and_water_do_not_overlap(self):
        c = self.result["context"]
        pts = np.asarray(c["positions_enu"]).reshape((-1,3))
        basin = shape(self.result["collision"]["nonwalkable_water"]["仙林/waters/003"]["plan"])
        materials = {g["id"]:g for g in c["groups"]}
        self.assertIn("paving-weathered-warm-grey", materials)
        self.assertIn("paving-warm-stone", materials)
        for g in c["groups"]:
            for t in np.asarray(g["indices"][:3*g["ground_triangles"]]).reshape((-1,3)):
                # The shared millimetre overlay can leave a tiny sliver at the pool rim.
                a = Polygon(pts[t,:2])
                if basin.intersects(a):
                    self.assertLess(basin.intersection(a).area, .012)

    def test_wall_is_seated_on_water_and_projects_over_the_coping(self):
        section = self.result["collision"]["pool_section"]
        self.assertAlmostEqual(section["water_surface_m"], section["packed_water_cell"]+.5)
        self.assertAlmostEqual(section["wall_visible_foot_m"], section["water_surface_m"])
        self.assertAlmostEqual(section["coping_top_m"]-section["dry_plaza_m"], .08)
        self.assertGreater(section["wall_top_m"]-section["coping_top_m"], .45)
        self.assertGreater(section["water_surface_m"], section["wall_mesh_bottom_m"])
        groups = self.result["author"]["groups"]
        water = next(q for q in groups["仙林/waters/003"] if q["material"] == "water")
        self.assertEqual({p[2] for p in water["positions"]}, {section["water_surface_m"]})
        wall = [p for q in groups[GATE+"/水幕墙"] for p in q["positions"]]
        self.assertAlmostEqual(max(p[2] for p in wall), section["wall_top_m"])
        self.assertAlmostEqual(min(p[2] for p in wall), section["wall_mesh_bottom_m"])

    def test_portal_centre_keeps_dry_support_and_headroom(self):
        c = self.result["context"]
        pts = np.asarray(c["positions_enu"]).reshape((-1,3))
        geometry = self.result["collision"]
        self.assertEqual(geometry["opening"], OPENING)
        p = shape(geometry["opening_plan"])
        corners = sorted(list(p.exterior.coords)[:-1], key=lambda xy: xy[1])
        self.assertEqual(len(corners),4)
        start, end = np.mean(corners[:2],axis=0), np.mean(corners[2:],axis=0)
        t = [v for group in c["groups"]
             for v in np.array(group["indices"][:3*group["ground_triangles"]]).reshape((-1,3))]
        index = STRtree([Polygon(pts[q,:2]) for q in t])
        v = [(shape(row["plan"]),row) for row in geometry["volumes"]]
        for step in np.linspace(.004,.996,121):
            pt = Point(start+(end-start)*step)
            self.assertTrue(p.covers(pt))
            ids = index.query(pt,predicate="intersects")
            self.assertGreaterEqual(len(ids),1)
            a,b,d = pts[t[ids[0]]]
            n = np.cross(b-a,d-a)
            z = a[2]-np.dot(n[:2],[pt.x-a[0],pt.y-a[1]])/n[2]
            for poly,row in v:
                if poly.intersects(pt.buffer(.24)):
                    self.assertGreater(row["bottom_m"],z+2.5)
        self.assertGreater(geometry["centre_preview_clearance_m"], 2.5)

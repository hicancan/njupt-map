"""Exercise the authored west transition on a sloping, independently split apron."""
import unittest
from types import SimpleNamespace

import numpy as np
import shapely as sh
from shapely.geometry import Polygon, Point, shape

from src.map.authored import load_layers, origin_of, project_local
from entries import install, resolve_entries


class EntryMesh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        layers = load_layers(names=("campuses", "building_forms"))
        origin = origin_of(layers)
        scene = SimpleNamespace(hosts={"library-sw": "仙林/图书馆"}, layers=layers,
                                polygon=lambda f: project_local(shape(f["geometry"]), origin))
        cls.entry, = resolve_entries(scene)

    def setUp(self):
        e = self.entry
        self.base = -15.5
        left, bottom, right, top = e.area.buffer(10).bounds
        # The original ground crosses above and below host Z. The last triangle
        # is a distant support, followed by a non-ground triangle in that batch.
        self.data = dict(trees=[], positions_enu=[
            left, bottom, -14., right, bottom, -15., right, top, -16., left, top, -15.,
            0., 0., 0., 0., -1., 0., 1., 0., 0., 1., 0., 3.],
            groups=[dict(id="paving-grey", indices=[0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7], ground_triangles=3)])
        self.material = dict(base_color="#666666", roughness=.9)

    def test_first_lip_all_centers_landing_and_single_surface(self):
        e = self.entry
        self.assertEqual((e.tiers, e.rise, e.run, e.landing), (36, .145, .39, 2.1))
        self.assertEqual({k.split("/")[-1] for k in e.replace_forms}, {"44", "61"})
        install(self.data, e, self.base, self.material)
        pts = np.array(self.data["positions_enu"]).reshape(-1, 3)
        paving, granite = self.data["groups"]
        self.assertEqual(paving["indices"][-6:], [4, 5, 6, 4, 6, 7])
        surfaces = np.concatenate([pts[np.asarray(g["indices"][:3*g["ground_triangles"]]).reshape(-1, 3)]
                                   for g in (paving, granite)])
        plan = [Polygon(t[:, :2]) for t in surfaces]
        self.assertTrue(all(p.exterior.is_ccw and p.area > 0 for p in plan))
        self.assertAlmostEqual(sum(p.area for p in plan), sh.union_all(plan).area, places=6)
        self.assertAlmostEqual(sh.union_all(plan).intersection(e.area).area, e.area.area, places=6)
        index = sh.STRtree(plan)

        def heights(u, v):
            x, y = e.frame.xy(u, v)
            heights = set()
            for i in index.query(Point(x, y), predicate="intersects"):
                a, b, c = surfaces[i]
                nx, ny, nz = np.cross(b-a, c-a)
                z = a[2] - (nx*(x-a[0]) + ny*(y-a[1]))/nz
                heights.add(round(z-self.base, 6))
            return heights

        for offset in (-6., 0., 6.):
            v = (e.left+e.right)/2 + offset
            for i in range(e.tiers):
                start = e.toe + i*e.run
                self.assertEqual(heights(start-.01, v), {round(i*e.rise, 6)})
                self.assertEqual(heights(start+.01, v), {round((i+1)*e.rise, 6)})
                self.assertEqual(heights(start+e.run/2, v), {round((i+1)*e.rise, 6)})
            self.assertEqual(heights(e.upper-e.landing/2, v), {e.floor})
        # Vertical side walls and risers are visible but not walking surfaces.
        rest = pts[np.asarray(granite["indices"][3*granite["ground_triangles"]:]).reshape(-1, 3)]
        self.assertTrue(len(rest))
        self.assertTrue(all(Polygon(t[:, :2]).area == 0 for t in rest))

    def test_unrelated_host_has_no_replacement(self):
        self.assertEqual(resolve_entries(SimpleNamespace(
            hosts={"restaurant": "仙林/一食堂"}, layers={"building_forms": []})), ())

    def test_missing_terrain_or_obstructed_approach_rejected(self):
        self.data["trees"] = [{"position_enu": [*self.entry.area.centroid.coords[0], self.base]}]
        with self.assertRaisesRegex(ValueError, "tree"):
            install(self.data, self.entry, self.base, self.material)
        self.data["trees"] = []
        self.data["groups"][0]["ground_triangles"] = 1
        with self.assertRaisesRegex(ValueError, "complete support"):
            install(self.data, self.entry, self.base, self.material)

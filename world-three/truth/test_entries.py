"""Exercise the authored west transition on a sloping, independently split apron."""
import unittest
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import shapely as sh
from shapely.geometry import Polygon, Point, shape

from src.map.authored import load_layers, origin_of, project_local
from entries import install, resolve_entries
from riser_paint import bind_risers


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

    def test_paint_is_only_a_chart_on_the_existing_west_faces(self):
        e = self.entry
        install(self.data, e, self.base, self.material)
        bare = deepcopy(self.data)
        bind_risers(self.data, [e], lambda host: self.base)
        mural = self.data.pop("riser_paint")
        self.assertEqual(self.data, bare)  # including the complete support and wall indices
        self.assertEqual((mural["entry_id"], mural["material_id"]), (e.id, e.material))
        self.assertEqual(len(mural["rows"]), 36)
        self.assertEqual(len(set(mural["triangles"])), 72)
        self.assertEqual(len(set(mural["bands"])), 7)
        self.assertEqual((len(mural["ribbon"])-1) % 3, 0)
        self.assertTrue(mural["doves"] and mural["clouds"])
        granite, = (g for g in self.data["groups"] if g["id"] == e.material)
        self.assertGreaterEqual(min(mural["triangles"]), granite["ground_triangles"])
        xyz = np.array(bare["positions_enu"]).reshape(-1, 3)
        faces = np.array(granite["indices"]).reshape(-1, 3)
        a, b, c = xyz[faces[mural["triangles"]]].transpose(1, 0, 2)
        normals = np.cross(b-a, c-a)
        self.assertTrue(np.all(normals[:, 0] < 0))
        np.testing.assert_allclose(normals[:, 1:], 0, atol=1e-8)
        for i, row in enumerate(mural["rows"]):
            # Facing east: the north end is image-left, and every
            # physical rise must advance the continuous image exactly once.
            z = self.base + i*e.rise
            want = [(e.toe + i*e.run, n, h)
                    for h in (z, z+e.rise) for n in (e.right, e.left)]
            np.testing.assert_allclose(xyz[row], want, rtol=0, atol=1e-8)
            pair = faces[mural["triangles"][2*i:2*i+2]]
            self.assertEqual(set(pair.flat), set(row))
        bind_risers(self.data, [], lambda host: self.base)
        self.assertEqual(self.data, bare)
        first = 3*mural["triangles"][0]
        del granite["indices"][first:first+3]
        with self.assertRaisesRegex(ValueError, "vertical faces"):
            bind_risers(self.data, [e], lambda host: self.base)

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

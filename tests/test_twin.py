"""Binary contract, spatial identity, ambient occlusion and build isolation."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import Polygon

from src.twin.coarse import coarse_parts
from src.twin.components import window
from src.twin.mesh import Part, flat, walls
from src.twin.pack import NONE, COARSE, PALETTE, Instance, Section, encode, mesh_from, read_section

ROOT = Path(__file__).resolve().parents[1]


class MeshTests(unittest.TestCase):
    def test_quantized_index_round_trip(self):
        part = Part('wall')
        part.quad((2., 0., 0.), (6., 0., 0.), (6., 3., 0.), (2., 3., 0.),
                  (0., 0.), (4., 0.), (4., 3.), (0., 3.), (.5, 1., 1., .5))
        mesh = mesh_from(part, 7, palette=True)
        inst = Instance(0, 14., 15., 16., .3, 8, 4, 0)
        tables, vertices, indices, instances = read_section(encode(Section([mesh], [inst])))
        fv, nv, fi, ni, scale, material, flags = tables[0]
        self.assertEqual((fv, nv, fi, ni, material, flags), (0, 4, 0, 6, 7, PALETTE))
        self.assertEqual(indices.tolist(), [0, 1, 2, 0, 2, 3])
        v = vertices[indices]
        np.testing.assert_allclose(v['p'] * scale, mesh.positions, atol=scale)
        np.testing.assert_allclose(v['n'] / 127., mesh.normals, atol=1/127)
        np.testing.assert_allclose(v['uv'] / 64., mesh.uvs, atol=1/64)
        np.testing.assert_allclose(v['ao'] / 255., mesh.ao, atol=1/255)
        row = instances[0]
        self.assertEqual((*row[:3], *row[7:11]), (14., 15., 16., 0, 8, 4, 0))
        self.assertAlmostEqual(2 * np.arctan2(row[5], row[6]), .3, places=4)

    def test_index_weld_keeps_shading_seams(self):
        tri = ((0., 0., 0.), (2., 0., 0.), (0., 3., 0.))
        part = Part('wall')
        part.tri(*tri, (0., 0.), (2., 0.), (0., 3.))
        part.tri(*tri, (0., 0.), (2., 0.), (0., 3.), (.5, 1., 1.))
        part.tri(*tri, (1., 0.), (2., 0.), (0., 3.))
        part.tri(*reversed(tri), (0., 3.), (2., 0.), (0., 0.))
        _, verts, indices, _ = read_section(encode(Section([mesh_from(part, 0)])))
        self.assertEqual(len(verts), 8)
        self.assertEqual(len(indices), 12)
        self.assertEqual(len(set(indices[[0, 3, 6, 11]])), 4)

    def test_lod_cap_keeps_height_and_courtyard(self):
        outline = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)],
                          [[(3, 3), (7, 3), (7, 7), (3, 7)]])
        parts = coarse_parts([(outline, 0., 12.), (outline, 12., 12.4)], 'wall', 'roof')
        self.assertEqual({p[2] for p in parts['roof'].positions}, {12.4})
        self.assertEqual({p[2] for p in parts['wall'].positions}, {0., 12.4})
        roof = np.array(parts['roof'].positions).reshape(-1, 3, 3)
        normals = np.cross(roof[:, 1] - roof[:, 0], roof[:, 2] - roof[:, 0])
        self.assertAlmostEqual(.5 * normals[:, 2].sum(), 84.)

    def test_local_receivers_and_unchanged_palette_ao(self):
        outer = [(0, 0), (12, 0), (12, 12), (0, 12)]
        inner = [(4, 4), (4, 8), (8, 8), (8, 4)]
        polygon = Polygon(outer, [inner])
        wall = Part('brick')
        walls(wall, polygon, 0., 10.)
        building = mesh_from(wall, 0, receiver='building')
        foot = building.positions[:, 2] == 0
        court = building.positions[:, 0] == 4
        self.assertLess(building.ao[foot & court].mean(), building.ao[foot & ~court].mean())
        self.assertLess(building.ao[foot].max(), building.ao[~foot].min())
        underside = Part('cornice')
        flat(underside, Polygon(outer), 10., up=False)
        self.assertLess(mesh_from(underside, 0, receiver='building').ao.max(), .7)
        frame = window(dict(w_m=2., h_m=1.5, frame_m=.05, reveal_m=.2))['frame']
        baked = mesh_from(frame, 0, receiver='window')
        self.assertLess(baked.ao[baked.positions[:, 1] == 0].mean(), baked.ao[baked.positions[:, 1] == .2].mean())
        np.testing.assert_equal(mesh_from(frame, 0, palette=True, receiver='window').ao, frame.ao)


class CampusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.out = cls.root / 'reference'
        cls.compile(ROOT, cls.out)
        cls.manifest = json.loads((cls.out / 'manifest.json').read_bytes())
        cls.blob = (cls.out / 'twin.pack').read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def compile(root, dest):
        subprocess.run([sys.executable, '-m', 'src.twin', '--out', str(dest)],
                       cwd=root, check=True, capture_output=True)

    def test_isolated_compiler_is_bit_identical(self):
        # A fresh checkout containing only source code and authored inputs. No symlink
        # back to the checkout and no observations or bindings, even during import.
        clean = self.root / 'clean'
        for path in ('src', 'map/layers', 'twin/vocabulary', 'twin/buildings', 'twin/landscape'):
            shutil.copytree(ROOT / path, clean / path, ignore=shutil.ignore_patterns('__pycache__'))
        self.assertFalse((clean / 'observations').exists())
        self.assertFalse((clean / 'bindings').exists())
        dest = clean / 'out'
        self.compile(clean, dest)
        for name in ('manifest.json', 'twin.pack'):
            self.assertEqual((self.out / name).read_bytes(), (dest / name).read_bytes(), name)

    def test_section_indices_and_building_identity(self):
        """eager, palette, then chunks, back to back; the palette holds only shared meshes and no instances; every other
        section numbers its own meshes after the palette's; only eager carries coarse masses."""
        m = self.manifest
        ranges = [m['eager'], m['palette'], *m['chunks']]
        offset, coarse = 0, set()
        count = m['palette']['count']
        for i, r in enumerate(ranges):
            self.assertEqual(r['offset'], offset)
            meshes, vertices, idx, instances = read_section(self.blob[offset:offset + r['length']])
            offset += r['length']
            self.assertEqual([bool(row[6] & PALETTE) for row in meshes], [i == 1] * len(meshes))
            for fv, nv, fi, ni, scale, mat, _ in meshes:
                self.assertGreater(nv, 0)
                self.assertLessEqual(fv + nv, len(vertices))
                self.assertLessEqual(fi + ni, len(idx))
                self.assertLess(int(idx[fi:fi+ni].max()), nv)
                self.assertEqual(ni % 3, 0)
                self.assertLess(mat, len(m['materials']))
            if i == 1:
                self.assertEqual(len(meshes), count)
                self.assertEqual(instances, [])
                continue
            detailed = set()
            for row in instances:
                mesh, bid, room, flags = row[7:11]
                self.assertLess(mesh, count + len(meshes))
                if i == 0:
                    self.assertGreaterEqual(mesh, count)
                if bid != NONE:
                    self.assertLess(bid, len(m['buildings']))
                if room != NONE:
                    self.assertLess(room, len(m['rooms']))
                if flags & COARSE:
                    self.assertEqual(i, 0)
                    self.assertNotEqual(bid, NONE)
                    coarse.add(bid)
                elif i and bid != NONE:
                    detailed.add(bid)
            if i > 1:
                self.assertEqual(detailed, set(r['buildings']))
                self.assertTrue(detailed <= coarse)
        self.assertEqual(offset, len(self.blob))
        self.assertEqual(coarse, set(range(len(m['buildings']))))


if __name__ == '__main__':
    unittest.main()

"""Binary contract, spatial identity, ambient occlusion and build isolation."""
import copy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib

import numpy as np
from shapely.geometry import Polygon

from twinview_compile.coarse import coarse_parts
from twinview_compile.components import window
from twinview_compile.mesh import Part, flat, walls
from twinview_compile.pack import (COARSE, MAX_SECTION_SIZE, NONE, PALETTE, Instance, Section, decode_section,
                           encode, load_pack, mesh_from, read_packed_section, read_section, validate_pack, write)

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


class WireTests(unittest.TestCase):
    def test_one_complete_raw_stream_with_exact_decoded_length(self):
        raw = encode(Section(instances=[Instance(0, 1., 2., 3.)]))
        wire = zlib.compress(raw, level=9, wbits=-15)
        self.assertEqual(decode_section(wire, len(raw)), raw)
        for label, bad, size in (
            ('short input', wire[:-1], len(raw)),
            ('extra data', wire + b'\0', len(raw)),
            ('concatenated streams', wire + wire, len(raw)),
            ('zlib wrapper', zlib.compress(raw), len(raw)),
            ('gzip wrapper', zlib.compress(raw, wbits=31), len(raw)),
            ('decoded overrun', wire, len(raw) - 1),
            ('decoded underrun', wire, len(raw) + 1),
            ('excessive allocation', wire, MAX_SECTION_SIZE + 1),
        ):
            with self.subTest(label=label), self.assertRaises(ValueError):
                decode_section(bad, size)

    def test_valid_stream_is_not_enough_for_an_njts_section(self):
        raw = encode(Section())
        for bad in (b'\0' * len(raw), raw + b'\0', raw[:4] + b'\xff' * 4 + raw[8:]):
            wire = zlib.compress(bad, wbits=-15)
            with self.subTest(raw=bad), self.assertRaisesRegex(ValueError, 'NJTS'):
                read_packed_section(wire, {'offset': 0, 'length': len(wire), 'raw_length': len(bad)})

    def test_writer_ranges_and_layout_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            manifest = {"materials": []}
            raw = encode(Section())
            size = write(path, manifest, Section(), Section(), [('0_0', [0, 0, 128, 128], [], Section(), [])])
            loaded, wire = load_pack(path)
            self.assertEqual({p.name for p in path.iterdir()}, {'manifest.json', 'twin.pack'})
        self.assertEqual(loaded, manifest)
        self.assertEqual(loaded['format'], 'njupt-twin/2')
        self.assertEqual(len(wire), size)
        for span in (loaded['eager'], loaded['palette'], *loaded['chunks']):
            start = span['offset']
            isolated = wire[start:start + span['length']]
            self.assertEqual(len(raw), span['raw_length'])
            self.assertEqual(zlib.decompress(isolated, wbits=-15), raw)
        for name, edit in (
            ('old manifest', lambda m: m.update(format='njupt-twin/1')),
            ('uncanonical file', lambda m: m.update(pack='other.pack')),
            ('missing decoded length', lambda m: m['eager'].pop('raw_length')),
            ('zero-length span', lambda m: m['eager'].update(length=0)),
            ('invalid offset type', lambda m: m['eager'].update(offset=False)),
            ('wrong chunk table', lambda m: m.update(chunks={})),
            ('gap', lambda m: m['palette'].update(offset=m['palette']['offset'] + 1)),
            ('overlap', lambda m: m['palette'].update(offset=m['palette']['offset'] - 1)),
        ):
            bad = copy.deepcopy(loaded)
            edit(bad)
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_pack(bad, len(wire))
        for wrong_size in (len(wire) - 1, len(wire) + 1):
            with self.assertRaisesRegex(ValueError, 'size'):
                validate_pack(loaded, wrong_size)


class CampusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.out = cls.root / 'reference'
        cls.compile(ROOT, cls.out)
        cls.manifest, cls.blob = load_pack(cls.out)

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
        shutil.copy2(ROOT / 'map/terrain-grade.json', clean / 'map/terrain-grade.json')
        # The signed grid and descriptor are ordinary released author inputs,
        # not raw observations or a reverse dependency on the source DSM.
        for file in ('index.json','heights.i16le'):
            target=clean/'map/terrain-region'/file
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(ROOT/'map/terrain-region'/file,target)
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
            meshes, vertices, idx, instances = read_packed_section(self.blob, r)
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

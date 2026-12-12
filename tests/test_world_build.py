"""Small format tests; the separate full-campus oracle checks authored feature coverage."""
from io import BytesIO
import tarfile
import unittest

import numpy as np
from shapely.geometry import box
import zstandard

from src.world.build import archive_bytes
from src.world.grid import Grid


class WorldBuildTest(unittest.TestCase):
    def test_centres_and_axis_order(self):
        grid = Grid(-1, -2, 3, 2)
        np.testing.assert_array_equal(
            grid.mask(box(-0.8, -1.7, -0.3, -1.1)),
            [[True, False, False], [False, False, False]],
        )
        self.assertFalse(grid.mask(box(-1.1, -2.1, -0.95, -1.95)).any())

    def test_large_archive_retains_bounded_window_and_checksum(self):
        files = {"luanti/games/njupt/example.dat": b"0123456789" * 1_000_000}
        packed = archive_bytes(files)
        params = zstandard.get_frame_parameters(packed)
        self.assertLessEqual(params.window_size, 8 * 1024 * 1024)
        self.assertTrue(params.has_checksum)
        with tarfile.open(fileobj=BytesIO(zstandard.ZstdDecompressor().decompress(packed))) as archive:
            self.assertEqual(archive.extractfile(next(iter(files))).read(), next(iter(files.values())))

    def test_archive_deterministic_and_rooted(self):
        files = {"luanti/worlds/njupt/world.mt": b"gameid = njupt\n",
                 "luanti/games/njupt/game.conf": b"title = Campus\n"}
        result = archive_bytes(files)
        self.assertEqual(result, archive_bytes(dict(reversed(files.items()))))
        with tarfile.open(fileobj=BytesIO(zstandard.ZstdDecompressor().decompress(result))) as archive:
            self.assertEqual([m.name for m in archive], sorted(archive.getnames()))
            for member in archive:
                self.assertEqual(member.name.split("/")[0], "luanti")
                self.assertEqual((member.mtime, member.uid, member.gid), (0, 0, 0))
            for name, payload in files.items():
                self.assertEqual(archive.extractfile(name).read(), payload)


if __name__ == "__main__":
    unittest.main()

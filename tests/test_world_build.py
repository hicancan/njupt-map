"""Small format tests; the separate full-campus oracle checks authored feature coverage."""
from io import BytesIO
from pathlib import Path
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

    def test_shipped_campus_enables_creative_mode_without_damage(self):
        world = Path(__file__).resolve().parents[1] / "world" / "world.mt"
        for name, expected in (("creative_mode", "true"), ("enable_damage", "false")):
            values = []
            for line in world.read_text(encoding="utf-8").splitlines():
                key, separator, value = line.partition("=")
                if separator and key.strip() == name:
                    values.append(value.strip())
            self.assertEqual(values, [expected], f"world.mt must set {name} exactly once")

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

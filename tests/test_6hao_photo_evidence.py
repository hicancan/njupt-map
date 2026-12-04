"""The source inventory is reproducible without requiring private images in the repository."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "bindings" / "6hao"
spec = importlib.util.spec_from_file_location("six_sources", FOLDER / "verify_sources.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class SixPhotoEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.inventory = json.loads((FOLDER / "source-inventory.json").read_bytes())

    def test_ten_hashes_five_depicted_storeys(self):
        rows = self.inventory["source"]
        self.assertEqual(audit.check_sources(rows), {1:2,2:2,3:1,4:2,5:3})
        self.assertTrue(all(set(r)=={"file","sha256","floor"} for r in rows))

    def test_bad_basename_and_repeated_digest_rejected(self):
        for patch in ({"file":"../private.jpg"}, {"sha256":self.inventory["source"][0]["sha256"]}):
            with self.subTest(patch=list(patch)):
                rows = [x.copy() for x in self.inventory["source"]]
                rows[-1].update(patch)
                with self.assertRaises(ValueError):
                    audit.check_sources(rows)

    def test_model_storeys_do_not_come_from_photo_count(self):
        result = audit.model_z(ROOT,self.inventory["building"])
        self.assertEqual(result["above_ground_floor_ids"],list(range(1,7)))
        self.assertEqual(result["offsets_from_model_seat_m"], [0,4,7.58,11.16,14.74,18.32])
        self.assertEqual(result["model_solid_top_m"],21.9)

"""The owner-supplied cohort can be audited without local photos or footage."""
import json
from pathlib import Path
import unittest

from src.observations.review_export import inputs, map_records
from src.observations.video_review import validate_annotation

ROOT = Path(__file__).resolve().parents[1]
COHORT = "arrival_batch_exterior_semantic_timeline"


class CampusExteriorArrival(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, annotations, topology, campus = inputs(ROOT)
        cls.sources = cls.catalog["sources"]
        cls.entries = [d for d in annotations if d["review"]["method"] == COHORT]
        records = map_records(campus)
        cls.asset_ids = {r["asset_id"] for r in records}
        cls.feature_ids = {r["map_feature_id"] for r in records if r.get("map_feature_id")}
        cls.place_ids = set(topology.get("places", {}))
        cls.index = json.loads((ROOT / "bindings/campus-exterior/references.json").read_bytes())

    def test_every_video_covers_its_timeline_without_moving_frames(self):
        self.assertEqual(len(self.entries), 14)
        self.assertEqual(sum(len(a["segments"]) for a in self.entries), 93)
        self.assertEqual(sum(a["review"]["seen_sheet_count"] for a in self.entries), 46)
        for a in self.entries:
            sid = a["source_id"]
            with self.subTest(video=sid):
                self.assertEqual(self.sources[sid]["redistribution"]["status"], "local_only")
                self.assertEqual(self.sources[sid]["selection_status"], "timeline_screened")
                self.assertEqual(validate_annotation(a, self.sources, self.asset_ids,
                                                     self.feature_ids, self.place_ids), [])
                for s in a["segments"]:
                    self.assertFalse(s["selected_frame_pts_seconds"])
                    for p in s.get("review_seek_seconds", []):
                        self.assertGreaterEqual(p, s["start_seconds"])
                        self.assertLess(p, s["end_seconds"])

    def test_no_untied_gate_service_center_or_numbered_dorm_is_promoted(self):
        c = self.index["catalog_map"]
        self.assertEqual(c["仙林/西门"]["clips"], {})
        self.assertTrue(c["仙林/东门"]["clips"])
        self.assertEqual(set(c["仙林/东门"]["clips"].values()), {"direction_only"})
        self.assertNotIn("BV15M411d7go@458.8", c["仙林/学生事务服务中心"]["clips"])
        self.assertEqual(c["仙林/门诊部"]["clips"]["BV15M411d7go@458.8"], "exterior")
        self.assertEqual(c["仙林/兰苑"]["clips"]["BV15M411d7go@713"], "group")
        for n in range(7, 13):
            self.assertNotIn("BV15M411d7go@713", c[f"仙林/兰苑{n}栋"]["clips"])
        window = "BV15M411d7go@576.2"
        self.assertEqual(c["仙林/南区运动场"]["clips"][window], "exterior")
        self.assertNotIn(window, c["仙林/北区运动场"]["clips"])
        self.assertEqual(self.index["clips"][window]["eligibility"], "excluded_historical")

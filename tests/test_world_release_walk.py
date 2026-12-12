import json
from io import BytesIO
from PIL import Image
from pathlib import Path
import tempfile
import unittest

from src.world.release_walk import FLAGS, ROUTES, digest, seal, verify


SOURCE = "c" * 40


class TestReleaseWalk(unittest.TestCase):
    def setUp(self):
        store = tempfile.TemporaryDirectory()
        self.addCleanup(store.cleanup)
        self.work = Path(store.name)
        self.pack = self.work / "world.pack"
        self.pack.write_bytes(b"release fixture")
        self.report_path = self.work / "gate.json"
        identity = {"source_commit": SOURCE, "pack_sha256": digest(self.pack.read_bytes())}
        self.report = {
            "schema": "world-walk/v1", "pass": True, "engine": "engine-version",
            "wasm_sha256": "a" * 64, "bridge_sha256": "b" * 64, "routes": {}, **identity,
        }
        for key, id_ in zip(ROUTES, ("仙林/图书馆", "仙林/店段/末站", "仙林/一食堂/entrance/01")):
            def artifact(name, raw):
                relative = f"{key}/{name}"
                file = self.work / relative
                file.parent.mkdir(exist_ok=True)
                file.write_bytes(raw)
                return {"path": relative, "sha256": digest(raw)}
            stream = BytesIO()
            Image.new("RGB", (320, 180)).save(stream, format="PNG")
            shots = [{"kind": kind, "frame": n, **artifact(kind + ".png", stream.getvalue())}
                     for kind, n in (("start", 1), ("end", 201))]
            positions = [[48, -16.5, -829 + n / 2] for n in range(201)]
            rows = [json.dumps({"frame": n, "pos": pos, "velocity": [0, 0, 5], "dt": .1,
                                "controls": {"up": True, **dict.fromkeys(
                                    ("down", "left", "right", "jump", "sneak", "aux"), False)},
                                "support": {"material": "campus:asphalt", "top": -16.5},
                                **dict.fromkeys(FLAGS, False)})
                    for n, pos in enumerate(positions, 1)]

            self.report["routes"][key] = {
                **identity, "status": "PASS", "spawn": [48, -16.5, -829],
                "target": {"id": id_, "evidence": "confirmed field reference",
                           "x": 48, "z": -729, "radius_m": 1.5},
                "end": [48, -16.5, -729], "distance_m": 100.0, "frames": 201,
                "counts": dict.fromkeys(("wet", "flight", "jump", "teleport", "collision",
                                         "stalled", "unsupported"), 0),
                "trace": artifact("trace.jsonl", ("\n".join(rows) + "\n").encode()),
                "shots": shots,
            }

    def save(self):
        self.report_path.write_text(json.dumps(self.report))

    def test_seals_three_routes(self):
        self.save()
        result = seal(self.pack, self.report_path, SOURCE, self.work / "walk-evidence.zip")
        self.assertEqual(result["status"], "passed")

    def test_missing_or_unsigned_shops_blocks_all_output(self):
        self.report["routes"]["shops"]["status"] = "UNVERIFIED"
        self.save()
        output = self.work / "walk-evidence.zip"
        with self.assertRaisesRegex(ValueError, "shops:"):
            seal(self.pack, self.report_path, SOURCE, output)
        self.assertFalse(output.exists())

    def test_wrong_door_not_equivalent(self):
        self.report["routes"]["canteen"]["target"]["id"] = "仙林/一食堂/entrance/02"
        self.save()
        with self.assertRaisesRegex(ValueError, "wrong destination"):
            verify(self.pack, self.report_path, SOURCE)

    def test_wet_or_teleport_fails(self):
        for flag in ("wet", "teleport"):
            with self.subTest(flag=flag):
                self.report["routes"]["axis"]["counts"][flag] = 1
                self.save()
                with self.assertRaisesRegex(ValueError, "entered water"):
                    verify(self.pack, self.report_path, SOURCE)
                self.report["routes"]["axis"]["counts"][flag] = 0

    def test_no_reusing_old_screenshots_after_pack_change(self):
        self.save()
        self.pack.write_bytes(b"not observed by runtime")
        with self.assertRaisesRegex(ValueError, "exact pack"):
            verify(self.pack, self.report_path, SOURCE)

    def test_screenshot_or_trace_tampering_fails(self):
        self.save()
        (self.work / "axis/trace.jsonl").write_bytes(b'{}\n')
        with self.assertRaisesRegex(ValueError, "wrong evidence bytes"):
            verify(self.pack, self.report_path, SOURCE)

    def test_route_with_spawn_shortcut_or_wrong_arrival_fails(self):
        for field, value, message in (
            ("spawn", [48, -16.5, -790], "original South Gate"),
            ("end", [48, -16.5, -740], "reach the endpoint"),
        ):
            with self.subTest(field=field):
                row = self.report["routes"]["axis"]
                before = row[field]
                row[field] = value
                self.save()
                with self.assertRaisesRegex(ValueError, message):
                    verify(self.pack, self.report_path, SOURCE)
                row[field] = before

    def test_trace_report_cannot_hide_jump_or_teleport(self):
        trace = self.work / "axis/trace.jsonl"
        raw = trace.read_bytes().replace(b'"teleport": false', b'"teleport": true', 1)
        trace.write_bytes(raw)
        self.report["routes"]["axis"]["trace"]["sha256"] = digest(raw)
        self.save()
        with self.assertRaisesRegex(ValueError, "collision totals disagree"):
            verify(self.pack, self.report_path, SOURCE)

"""Synthetic clock tests only. Never relabel a bridge interval as a Luanti frame."""
import json
import unittest

from src.world.release_walk import bridge_summary


class TestCaptureClock(unittest.TestCase):
    def setUp(self):
        self.rows = [{"host_clock": n / 10, "controls": {"up": False}, "pos": [48, -16.5, -829]}
                     for n in range(1, 61)]
        self.shots = [{"kind": "doorway", "frame": 20, "sha256": "a" * 64}]
        self.pulses = [{"start_s": .5, "settled_s": .95}, {"start_s": 4.8, "settled_s": 5.1}]
        self.client = {
            "clock": {"basis": "performance.timeOrigin+performance.now()/ms", "outer_origin_ms": 100000,
                      "iframe_origin_ms": 100020, "sync": [
                          {"before_ms": t, "after_ms": t + 2, "epoch_ms": 100001 + t}
                          for t in (100, 6000)]},
            "keys": [{"ms": 100000 + t} for t in (500, 700, 4800, 5000)],
            "captures": [dict(self.shots[0], pause_ms=1400, shutter_ms=2005, end_ms=4700)],
            "positions": [], "raw_positions": [],
        }
        for ms, z in [(200, -829), (1000, -828.5), (5000, -828)]:
            msg = {"type": "position", "phase": "join" if ms == 200 else "move", "position": [48, -16.5, z]}
            self.client["raw_positions"].append({"ms": ms - 21, "line": "[studev-position] " + json.dumps(msg)})
            self.client["positions"].append({"ms": ms, "channel": "studev:world:v1", **msg})

    def audit(self):
        return bridge_summary(self.rows, self.client, self.pulses, self.shots)

    def test_proven_parked_shot_leaves_unexplained_tails_in_place(self):
        audit = self.audit()
        gap = audit["gaps"][0]
        self.assertEqual((gap["received_ms"], gap["stationary_ms"], gap["remaining_ms"]), (4000, 3298, 702))
        self.assertFalse(gap["needs_review"])
        self.assertEqual(audit["windows"][0]["kind"], "doorway")
        self.client["captures"][0]["end_ms"] = 3000
        self.assertTrue(self.audit()["gaps"][0]["needs_review"])

    def test_browser_keys_or_host_pulse_or_observed_motion_never_disappear(self):
        for state in ("browser_key", "host_pulse", "sim_key", "moving"):
            with self.subTest(state=state):
                self.setUp()
                if state == "browser_key":
                    self.client["keys"][2]["ms"] = 104000
                elif state == "host_pulse":
                    self.pulses[1]["start_s"] = 4
                elif state == "sim_key":
                    self.rows[27]["controls"]["up"] = True
                else:
                    self.rows[27]["pos"][0] += .02
                data = self.audit()["gaps"][0]
                self.assertTrue(data["needs_review"])
                self.assertEqual(data["stationary_ms"], 0)

    def test_unrelated_gap_and_post_batch_motion_remain_visible(self):
        self.rows[48]["host_clock"] = self.rows[47]["host_clock"]
        self.rows[48]["pos"][0] += .02
        report = self.audit()
        self.assertEqual(report["windows"][0]["reason"], "motion")
        self.assertEqual(report["gaps"][0]["stationary_ms"], 0)
        self.client["captures"][0].update(pause_ms=500, shutter_ms=605, end_ms=900, frame=6)
        self.shots[0]["frame"] = 6
        self.assertTrue(self.audit()["gaps"][0]["needs_review"])

    def test_clock_disagreement_and_missing_right_sample_get_no_credit(self):
        self.client["clock"]["sync"][1]["epoch_ms"] += 90
        report = self.audit()
        self.assertFalse(report["clock_aligned"])
        self.assertTrue(report["gaps"][0]["needs_review"])
        self.client["clock"]["sync"][1]["epoch_ms"] -= 90
        self.client["positions"].pop()
        self.client["raw_positions"].pop()
        self.assertEqual(self.audit()["windows"][0]["reason"], "unbracketed-positions")

    def test_mismatched_capture_or_raw_sender_fails(self):
        mark = self.client["captures"][0]
        mark["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "PNG"):
            self.audit()
        mark["sha256"] = self.shots[0]["sha256"]
        self.client["positions"][0]["position"][0] += .2
        with self.assertRaisesRegex(ValueError, "sender and receiver"):
            self.audit()

    def test_wrong_frame_and_disordered_spans_fail(self):
        self.client["captures"][0]["shutter_ms"] += 200
        with self.assertRaisesRegex(ValueError, "shutter frame"):
            self.audit()
        self.client["captures"][0]["end_ms"] = 2000
        with self.assertRaisesRegex(ValueError, "capture times"):
            self.audit()

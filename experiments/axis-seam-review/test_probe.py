"""Small offline checks for telemetry failure modes; no game or network needed."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from walk import Trace, valid_keys


def sample(seq, x=0, speed=0, foot=-16.5):
    return {
        "kind": "step",
        "frame": seq,
        "time": seq * 0.1,
        "dt": 0.1,
        "pos": [x, -16.5, -829],
        "velocity": [speed, 0, 0],
        "controls": {"up": True, "jump": False},
        "sweep_count": 0,
        "support": {"material": "campus:path", "top": foot},
        "player_box": [-0.3, 0, -0.3, 0.3, 1.7, 0.3],
        "collision_boxes": [],
        "free_move": False,
        "wet": False,
        "collision": False,
    }


class Telemetry(unittest.TestCase):
    def test_motion_held_by_client_is_not_a_physical_stop(self):
        trace = Trace()
        for i in range(1, 33):
            trace.record(sample(i, speed=4))
        self.assertTrue(trace.rows[-1]["stale"])
        self.assertFalse(any(f["stalled"] for f in trace.rows))

    def test_blocked_at_same_point_counts(self):
        trace = Trace()
        for i in range(1, 33):
            trace.record(sample(i))
        self.assertTrue(trace.rows[-1]["stalled"])

    def test_sliding_velocity_cannot_hide_a_pillar_stop(self):
        for in_contact, along, expected in [(True, 0, True), (False, 0, False), (True, 4, False)]:
            trace = Trace()
            for i in range(1, 33):
                r = sample(i, x=64.353, speed=-0.104)
                r.update(collision=in_contact, heading=0.026)
                r["velocity"][2] = along
                trace.record(r)
            self.assertEqual(trace.rows[-1]["stalled"], expected)

    def test_single_long_step_is_not_evidence_of_a_sustained_stop(self):
        trace = Trace()
        r = sample(1)
        r["dt"] = 3.5
        trace.record(r)
        self.assertFalse(trace.rows[-1]["stalled"])

    def test_physical_pulses_need_keys_in_order_receipts_and_bounded_reach(self):
        keys = [{"type": name, "code": "KeyW", "trusted": True} for name in ("keydown", "keyup")]
        pulses = [{"ack": True, "shift_m": 1.2}]
        self.assertTrue(valid_keys(keys, pulses))
        self.assertFalse(valid_keys([], []))
        self.assertFalse(valid_keys(keys[::-1], pulses))
        self.assertFalse(valid_keys([dict(keys[0], trusted=False), keys[1]], pulses))
        self.assertFalse(valid_keys(keys, [{"ack": False, "shift_m": 1.2}]))
        self.assertFalse(valid_keys(keys, [{"ack": True, "shift_m": 2.001}]))

    def test_street_and_door_anchors_are_distinct(self):
        plan = json.loads((Path(__file__).parent / "routes.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["shops"]["points"][-1], [218, -506])
        self.assertEqual(plan["shops"]["points"][-2], [210, -506])
        self.assertEqual(plan["shops"]["target"]["id"], "仙林/邮苑书店/临梅兰西街外场")
        for name in ("axis", "shops", "canteen"):
            self.assertEqual(
                plan[name]["points"][-1], [plan[name]["target"][k] for k in ("x", "z")]
            )

    def test_missing_or_dropped_frame_cannot_clear(self):
        trace = Trace()
        trace.receive(SimpleNamespace(text="WALK_BATCH " + json.dumps([sample(2)])))
        self.assertTrue(trace.errors)
        r = sample(1)
        r["sweep_count"] = 1
        with self.assertRaises(ValueError):
            trace.record(r)

    def test_screenshot_pause_does_not_extend_key_interval(self):
        trace = Trace()
        r = sample(1)
        r["dt"] = 8
        r["controls"]["up"] = False
        trace.record(r)
        trace.record(sample(2, speed=4))
        trace.record(sample(3, x=0.8, speed=4))
        self.assertAlmostEqual(trace.rows[-1]["w_interval_s"], 0.2)

    def test_sweep_is_not_an_extra_frame(self):
        trace = Trace()
        r = sample(1)
        r["sweep_count"] = 1
        s = {
            "kind": "sweep",
            "frame": 1,
            "index": 1,
            "wet": True,
            "unknown": False,
            "support": {"material": "", "top": False},
        }
        trace.receive(SimpleNamespace(text="WALK_BATCH " + json.dumps([s, r])))
        self.assertEqual(len(trace.rows), 1)
        self.assertTrue(trace.rows[0]["sweep_unverified"])
        self.assertFalse(trace.rows[0]["wet"])

    def test_observer_has_no_player_or_world_writes_other_than_heading(self):
        src = (Path(__file__).parent / "observe.lua").read_text(encoding="utf-8")
        for fn in [
            "set_pos(",
            "move_to(",
            "add_velocity(",
            "set_velocity(",
            "set_physics_override(",
            "set_node(",
            "swap_node(",
            "remove_node(",
            "set_player_privs(",
        ]:
            self.assertNotIn(fn, src)


if __name__ == "__main__":
    unittest.main()

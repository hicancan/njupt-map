import json
from io import BytesIO
from PIL import Image
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from src.world import release_walk
from src.world.release_walk import FLAGS, ROUTES, bridge_summary, digest, seal, verify


SOURCE = "c" * 40


def fixture_client(rows, pulses, shots):
    # Deterministic fixture clocks, not a capture or a release receipt.
    items, keys, raw = [], [], []
    for n, row in enumerate(rows, 1):
        row["host_clock"] = n / 10
        packet = {"type": "position", "phase": "move" if n > 1 else "join", "position": row["pos"]}
        items.append({"ms": n * 100, "channel": "studev:world:v1", **packet})
        raw.append({"ms": n * 100 - 11, "line": "[studev-position] " + json.dumps(packet)})
    for p in pulses:
        p.update(start_s=p["first"] / 10, settled_s=p["last"] / 10)
        for action, t in [("keydown", p["first"]), ("keyup", p["last"])]:
            keys.append({"type": action, "code": "KeyW", "trusted": True, "ms": 1000000 + t * 100})
    client = {
        "keys": keys, "positions": items, "raw_positions": raw,
        "clock": {"basis": "performance.timeOrigin+performance.now()/ms", "outer_origin_ms": 1000000,
                  "iframe_origin_ms": 1000010, "sync": [
                      {"before_ms": t, "after_ms": t + 2, "epoch_ms": 1000001 + t} for t in (20, 40000)]},
        "captures": [dict(kind=s["kind"], sha256=s["sha256"], frame=s["frame"],
                          pause_ms=s["frame"] * 100 + 1, shutter_ms=s["frame"] * 100 + 5,
                          end_ms=s["frame"] * 100 + 10) for s in shots],
    }
    client["bridge_audit"] = bridge_summary(rows, client, pulses, shots)
    return client


class TestReleaseWalk(unittest.TestCase):
    def setUp(self):
        store = tempfile.TemporaryDirectory()
        self.addCleanup(store.cleanup)
        self.work = Path(store.name)
        self.pack = self.work / "world.pack"
        self.pack.write_bytes(b"release fixture")
        self.report_path = self.work / "gate.json"
        self.policy_path = self.work / "policy.json"
        self.policy = {"schema": "world-walk-policy/v1", "routes": {}}
        identity = {"source_commit": SOURCE, "pack_sha256": digest(self.pack.read_bytes())}
        self.report = {
            "schema": "world-walk/v1", "pass": True, "engine": "engine-version",
            "validator_sha256": digest(Path(release_walk.__file__).read_bytes()),
            "wasm_sha256": "a" * 64, "bridge_sha256": "b" * 64, "routes": {}, **identity,
        }
        for key, id_ in zip(ROUTES, ("仙林/图书馆", "仙林/店段/末站", "仙林/一食堂/entrance/01",
                                    "仙林/way/1405/西桥头北侧", "仙林/way/1073/东曲接2897")):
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

            rows[-1] = rows[-1].replace('"up": true', '"up": false')
            pulses = []
            for end in range(5, 202, 4):
                rows[end-1] = rows[end-1].replace('"up": true', '"up": false')
                pulses.append({"first": end-3, "last": end, "ack": True, "shift_m": 2})
            samples = list(map(json.loads, rows))
            client = fixture_client(samples, pulses, shots)
            rows = list(map(json.dumps, samples))
            self.report["routes"][key] = {
                "client": artifact("client.json", json.dumps(client).encode()),
                "pulse_log": artifact("pulses.json", json.dumps(pulses).encode()),
                "raf": artifact("raf.json", b"[0]"),
                **identity, "status": "PASS", "spawn": [48, -16.5, -829],
                "target": {"id": id_, "evidence": "confirmed field reference",
                           "x": 48, "z": -729, "radius_m": 1.5},
                "end": [48, -16.5, -729], "distance_m": 100.0, "frames": 201,
                "counts": dict.fromkeys(("wet", "flight", "jump", "teleport", "collision",
                                         "stalled", "unsupported"), 0),
                "trace": artifact("trace.jsonl", ("\n".join(rows) + "\n").encode()),
                "shots": shots,
            }
            self.policy["routes"][key] = {
                "target": self.report["routes"][key]["target"].copy(),
                "witnesses": [
                    {"name": "fork", "xz": [48, -805], "radius_m": 3},
                    {"name": "original seam", "xz": [48, -760], "radius_m": 3},
                ],
            }

    def save(self):
        self.report_path.write_text(json.dumps(self.report))
        self.policy_path.write_text(json.dumps(self.policy))

    def test_seals_five_routes(self):
        self.save()
        result = seal(self.pack, self.report_path, SOURCE, self.work / "walk-evidence.zip", self.policy_path)
        self.assertEqual(result["status"], "passed")
        with ZipFile(self.work / "walk-evidence.zip") as zip_:
            for route in ROUTES:
                client = json.loads(zip_.read(route + "/client.json"))
                self.assertEqual(client["bridge_audit"]["positions"], 201)
                self.assertEqual(len(client["raw_positions"]), 201)
                self.assertEqual(len(client["captures"]), 2)

    def test_bad_capture_reference_or_rewritten_summary_is_rejected(self):
        walk = self.report["routes"]["axis"]
        path = self.work / walk["client"]["path"]
        raw = path.read_bytes()
        for field, problem in [("clock", "clock origins"), ("raw_positions", "raw bridge"),
                               ("captures", "capture window"), ("bridge_audit", "position audit")]:
            with self.subTest(field=field):
                client = json.loads(raw)
                del client[field]
                path.write_bytes(json.dumps(client).encode())
                walk["client"]["sha256"] = digest(path.read_bytes())
                self.save()
                with self.assertRaisesRegex(ValueError, problem):
                    verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_relative_client_path_and_actual_hash_required(self):
        record = self.report["routes"]["axis"]["client"]
        name = record["path"]
        for wrong in ("../" + name, "axis/../" + name, "canteen/client.json", "/tmp/client.json"):
            record["path"] = wrong
            self.save()
            with self.assertRaisesRegex(ValueError, "unsafe"):
                verify(self.pack, self.report_path, SOURCE, self.policy_path)
        record["path"] = name
        (self.work / name).write_bytes(b"{}")
        self.save()
        with self.assertRaisesRegex(ValueError, "wrong evidence bytes"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_no_capture_exception_to_simulation_sample_limit(self):
        axis = self.report["routes"]["axis"]
        path = self.work / axis["trace"]["path"]
        rows = list(map(json.loads, path.read_bytes().splitlines()))
        rows[-1]["dt"] = 1.001
        path.write_bytes(("\n".join(map(json.dumps, rows)) + "\n").encode())
        axis["trace"]["sha256"] = digest(path.read_bytes())
        self.save()
        with self.assertRaisesRegex(ValueError, "invalid runtime sample"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_previous_validator_does_not_authorize_a_new_zip(self):
        self.report["validator_sha256"] = "0" * 64
        self.save()
        with self.assertRaisesRegex(ValueError, "pinned validator"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_untrusted_key_is_rejected(self):
        run = self.report["routes"]["roundhall"]
        path = self.work / run["client"]["path"]
        path.write_bytes(path.read_bytes().replace(b'"trusted": true', b'"trusted": false', 1))
        run["client"]["sha256"] = digest(path.read_bytes())
        self.save()
        with self.assertRaisesRegex(ValueError, "missing trusted key"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_three_original_routes_no_longer_qualify(self):
        for key in ("lakepath", "roundhall"):
            self.report["routes"].pop(key)
        self.save()
        with self.assertRaisesRegex(ValueError, "all five named"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_both_new_routes_require_observed_corridors(self):
        for key in ("lakepath", "roundhall"):
            with self.subTest(route=key):
                row = self.policy["routes"][key]
                row["witnesses"].reverse()
                self.save()
                with self.assertRaisesRegex(ValueError, key + ": ordered corridor"):
                    verify(self.pack, self.report_path, SOURCE, self.policy_path)
                row["witnesses"].reverse()

    def test_missing_or_unsigned_shops_blocks_all_output(self):
        self.report["routes"]["shops"]["status"] = "UNVERIFIED"
        self.save()
        output = self.work / "walk-evidence.zip"
        with self.assertRaisesRegex(ValueError, "shops:"):
            seal(self.pack, self.report_path, SOURCE, output, self.policy_path)
        self.assertFalse(output.exists())

    def test_wrong_door_not_equivalent(self):
        self.report["routes"]["canteen"]["target"]["id"] = "仙林/一食堂/entrance/02"
        self.save()
        with self.assertRaisesRegex(ValueError, "differs from reviewed"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_wet_or_teleport_fails(self):
        for flag in ("wet", "teleport"):
            with self.subTest(flag=flag):
                self.report["routes"]["axis"]["counts"][flag] = 1
                self.save()
                with self.assertRaisesRegex(ValueError, "entered water"):
                    verify(self.pack, self.report_path, SOURCE, self.policy_path)
                self.report["routes"]["axis"]["counts"][flag] = 0

    def test_no_reusing_old_screenshots_after_pack_change(self):
        self.save()
        self.pack.write_bytes(b"not observed by runtime")
        with self.assertRaisesRegex(ValueError, "exact pack"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_screenshot_or_trace_tampering_fails(self):
        self.save()
        (self.work / "axis/trace.jsonl").write_bytes(b'{}\n')
        with self.assertRaisesRegex(ValueError, "wrong evidence bytes"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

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
                    verify(self.pack, self.report_path, SOURCE, self.policy_path)
                row[field] = before

    def test_trace_report_cannot_hide_jump_or_teleport(self):
        trace = self.work / "axis/trace.jsonl"
        raw = trace.read_bytes().replace(b'"teleport": false', b'"teleport": true', 1)
        trace.write_bytes(raw)
        self.report["routes"]["axis"]["trace"]["sha256"] = digest(raw)
        self.save()
        with self.assertRaisesRegex(ValueError, "collision totals disagree"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_route_cannot_choose_its_own_endpoint(self):
        self.report["routes"]["axis"]["target"]["x"] = 49.7
        self.save()
        with self.assertRaisesRegex(ValueError, "endpoint differs"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_route_cannot_skip_or_reorder_a_known_bottleneck(self):
        witnesses = self.policy["routes"]["axis"]["witnesses"]
        witnesses.reverse()
        self.save()
        with self.assertRaisesRegex(ValueError, "ordered corridor witness not observed: fork"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_portable_receipt_does_not_supply_unconfirmed_shop_target(self):
        self.policy["routes"]["shops"]["target"] = None
        self.save()
        with self.assertRaisesRegex(ValueError, "independently verified endpoint"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_large_state_gap_cannot_pass_even_at_a_plausible_speed(self):
        trace = self.work / "axis/trace.jsonl"
        rows = [json.loads(line) for line in trace.read_bytes().splitlines()]
        rows[40]["pos"][2] += 2
        rows[40]["dt"] = .5
        raw = ("\n".join(map(json.dumps, rows)) + "\n").encode()
        trace.write_bytes(raw)
        self.report["routes"]["axis"]["trace"]["sha256"] = digest(raw)
        self.save()
        with self.assertRaisesRegex(ValueError, "unverified displacement"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

    def test_idle_restart_requires_fresh_key_timing(self):
        trace = self.work / "axis/trace.jsonl"
        rows = [json.loads(line) for line in trace.read_bytes().splitlines()]
        rows[0]["controls"]["up"] = False
        rows[0]["dt"] = 1.4
        idle = [dict(rows[0], dt=.1) for _ in range(90)]
        rows[1:1] = idle
        for n, r in enumerate(rows, 1):
            r["frame"] = n
        resume = rows[91]
        resume["gap_s"] = 10.5
        resume["w_interval_s"] = .1
        walk = self.report["routes"]["axis"]
        pulses = self.work / walk["pulse_log"]["path"]
        presses = json.loads(pulses.read_bytes())
        for press in presses:
            press["first"] += len(idle)
            press["last"] += len(idle)
        walk["frames"] = len(rows)
        walk["shots"][-1]["frame"] = len(rows)
        client = self.work / walk["client"]["path"]
        client.write_bytes(json.dumps(fixture_client(rows, presses, walk["shots"])).encode())
        walk["client"]["sha256"] = digest(client.read_bytes())
        pulses.write_bytes(json.dumps(presses).encode())
        walk["pulse_log"]["sha256"] = digest(pulses.read_bytes())
        def rewrite():
            raw = ("\n".join(map(json.dumps, rows)) + "\n").encode()
            trace.write_bytes(raw)
            walk["trace"]["sha256"] = digest(raw)
            self.save()
        rewrite()
        verify(self.pack, self.report_path, SOURCE, self.policy_path)
        resume["w_interval_s"] = .5
        rewrite()
        with self.assertRaisesRegex(ValueError, "input-time total differs"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)
        resume["controls"]["up"] = False
        resume["w_interval_s"] = 0
        rewrite()
        with self.assertRaisesRegex(ValueError, "without fresh directional input"):
            verify(self.pack, self.report_path, SOURCE, self.policy_path)

"""Seal the five mandatory keyboard-only runtime walks for an exact world pack."""
import argparse
from bisect import bisect_right
from hashlib import sha256
import json
import struct
from math import ceil, dist, hypot, isfinite
from pathlib import Path, PurePosixPath
import re
import zipfile

ROUTES = ("axis", "shops", "canteen", "roundhall", "lakepath")
FORBIDDEN = ("wet", "flight", "jump", "teleport", "unsupported")
FLAGS = (*FORBIDDEN, "collision", "stalled")
DIRECTION = ("up", "down", "left", "right")
OTHER = ("jump", "sneak", "aux")
PNG = b"\x89PNG\r\n\x1a\n"
SHA = r"[0-9a-f]{64}"
SPAWN = (48.0, -829.0)  # published South Gate start, in world-engine coordinates
TARGETS = {
    "axis": {"仙林/图书馆", *[f"仙林/图书馆/entrance/{n:02d}" for n in (1, 2, 3)]},
    "canteen": {"仙林/一食堂/entrance/01"},
    "roundhall": {"仙林/way/1405/西桥头北侧"},
    "lakepath": {"仙林/way/1073/东曲接2897"},
}


def check(ok, error):
    if not ok:
        raise ValueError(error)


def digest(data):
    return sha256(data).hexdigest()


def exact_number(value):
    return type(value) in (int, float) and isfinite(value)


def coords(values, n):
    return isinstance(values, list) and len(values) == n and all(map(exact_number, values))


def capture(root, data, suffix):
    relative = PurePosixPath(data.get("path", ""))
    check(not relative.is_absolute() and relative.suffix == suffix
          and ".." not in relative.parts and "\\" not in str(relative), "unsafe evidence path")
    path = root / relative
    check(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),
          "evidence outside the run directory")
    raw = path.read_bytes()
    h = digest(raw)
    check(raw and h == data.get("sha256"), f"wrong evidence bytes: {relative}")
    return relative.name, raw


def witness_trace(rows, gates, prefix):
    next_frame = 0
    for gate in gates:
        center, radius = gate.get("xz"), gate.get("radius_m")
        check(coords(center, 2) and exact_number(radius) and 0 < radius <= 8
              and isinstance(gate.get("name"), str) and gate["name"].strip(),
              prefix + "invalid corridor witness specification")
        found = next((i for i in range(next_frame, len(rows))
                      if hypot(rows[i]["pos"][0]-center[0], rows[i]["pos"][2]-center[1])
                      <= radius and any(rows[i]["controls"][k] for k in DIRECTION)), None)
        check(found is not None, prefix + "ordered corridor witness not observed: " + gate["name"])
        next_frame = found + 1


def verify_trace(raw, frames, start, end, counts, distance, prefix, gates):
    rows = [json.loads(line) for line in raw.splitlines()]
    check(len(rows) == frames, prefix + "runtime trace does not contain every reported frame")
    tallies = dict.fromkeys(FLAGS, 0)
    key_frames, travel, previous = 0, 0., None
    forward_run = drive_since_move = 0.
    inactive_age = float("inf")
    for number, row in enumerate(rows, 1):
        check(isinstance(row, dict) and type(row.get("frame")) is int and row["frame"] == number,
              prefix + f"out-of-order frame {number}")
        pos, velocity, dt = row.get("pos"), row.get("velocity"), row.get("dt")
        check(coords(pos, 3) and coords(velocity, 3) and exact_number(dt)
              and 0 < dt <= (3 if number == 1 else 1),
              prefix + f"invalid runtime sample {number}")
        support, keys = row.get("support", {}), row.get("controls", {})
        check(isinstance(support.get("material"), str) and support["material"] and
              (support.get("top") is None or exact_number(support["top"])),
              prefix + f"missing collision-support observation in frame {number}")
        check(all(type(keys.get(k)) is bool for k in (*DIRECTION, *OTHER))
              and not any(keys[k] for k in OTHER), prefix + "non-directional movement input")
        moving = any(keys[k] for k in DIRECTION)
        check(number != 1 or dt <= 1 or not moving, prefix + "movement during initialization gap")
        key_frames += moving
        forward_run = forward_run + dt if keys["up"] else 0.
        drive_since_move += dt if moving else 0.
        inactive_age = 0. if moving else inactive_age + dt
        if "w_interval_s" in row:
            reported = row["w_interval_s"]
            check(exact_number(reported) and abs(reported - forward_run) < 1e-5,
                  prefix + f"input-time total differs in frame {number}")
        check(not any(row.get(k) for k in ("unknown", "gap_warning", "sweep_unverified")),
              prefix + f"unreliable support or motion in frame {number}")
        check(all(type(row.get(k)) is bool for k in FLAGS),
              prefix + f"malformed runtime flags in frame {number}")
        for flag in FLAGS:
            tallies[flag] += row[flag]
        if previous:
            delta = hypot(pos[0] - previous[0], pos[2] - previous[2])
            # A browser state can arrive between Lua ticks. Use the recorded
            # position-update interval, while retaining the 2 m evidence cap.
            span = row.get("gap_s", dt)
            check(exact_number(span) and span >= 0, prefix + "invalid position update interval")
            # A deliberately idle camera is not a telemetry gap while walking.
            # When the last observed position was long ago, only allow a fresh
            # direction pulse independently verified in the per-step controls.
            if span > 1.5 and delta > .10:
                check(0 < drive_since_move <= 1.5 and inactive_age < .45,
                      prefix + "long update gap without fresh directional input")
            evidence_time = max(dt, span) if span <= 1.5 else drive_since_move
            check(delta <= 2 and delta <= 8 * evidence_time + .6,
                  prefix + f"unverified displacement in frame {number}")
            if delta > .001:
                drive_since_move = forward_run = 0.
            if delta > 1:
                samples = row.get("sweep")
                check(isinstance(samples, list) and len(samples) >= ceil(delta/.5)-1
                      and row.get("sweep_unverified") is False,
                      prefix + f"missing collision sweep in frame {number}")
                for probe in samples:
                    check(probe.get("frame") == number and probe.get("wet") is False
                          and probe.get("unknown") is False
                          and bool(probe.get("collision_boxes"))
                          and exact_number(probe.get("support", {}).get("top")),
                          prefix + f"unproved collision sweep in frame {number}")
            travel += delta
        previous = pos
    start_pos, end_pos = rows[0]["pos"], rows[-1]["pos"]
    near = lambda a, b: hypot(a[0] - b[0], a[2] - b[2]) <= .45 and abs(a[1] - b[1]) <= .7
    check(near(start_pos, start) and near(end_pos, end), prefix + "start/end are not from the trace")
    check(key_frames >= 40 and abs(travel - distance) <= max(.8, distance * .03),
          prefix + "reported distance was not traced from walking input")
    check(tallies == {k: counts[k] for k in FLAGS}, prefix + "trace and collision totals disagree")
    witness_trace(rows, gates, prefix)
    return rows


def verify_pulses(rows, client, pulses, prefix):
    keys, positions = client.get("keys"), client.get("positions")
    check(isinstance(pulses, list) and bool(pulses)
          and isinstance(keys, list) and len(keys) == 2 * len(pulses)
          and all(k.get("type") == ("keydown", "keyup")[i % 2]
                  and k.get("code") == "KeyW" and k.get("trusted") is True
                  for i, k in enumerate(keys)), prefix + "missing trusted key events")
    check(isinstance(positions, list) and any(p.get("phase") == "move" for p in positions)
          and all(p.get("phase") != "teleport" for p in positions),
          prefix + "invalid client motion")
    previous = 0
    for press in pulses:
        first, last = press.get("first"), press.get("last")
        check(type(first) is int and type(last) is int and 1 < first <= last <= len(rows)
              and first > previous and press.get("ack") is True,
              prefix + "incomplete keyboard evidence")
        start, end = rows[first-2]["pos"], rows[last-1]["pos"]
        shift = hypot(start[0]-end[0], start[2]-end[2])
        check(shift <= 2 and exact_number(press.get("shift_m"))
              and abs(press["shift_m"] - shift) < 1e-5
              and not rows[last-1]["controls"]["up"]
              and any(row["controls"]["up"] or row.get("delta_m", 0) > .001
                      for row in rows[first-1:last]), prefix + "pulse displacement mismatch")
        previous = last


def bridge_summary(rows, client, pulses, shots):
    """Audit bridge silence only. Never erase a sample or excuse a movement violation."""
    clock = client.get("clock", {})
    origin, inner = clock.get("outer_origin_ms"), clock.get("iframe_origin_ms")
    check(clock.get("basis") == "performance.timeOrigin+performance.now()/ms"
          and exact_number(origin) and exact_number(inner) and 0 < origin <= inner,
          "missing bridge clock origins")
    raw, events = client.get("raw_positions"), client["positions"]
    check(isinstance(raw, list) and len(raw) == len(events) >= 2, "missing raw bridge positions")
    send, receive = [], []
    marker = "[studev-position] "
    for item, dest in zip(raw, events, strict=True):
        line = item.get("line", "")
        check(line.startswith(marker) and len(line) <= 4096, "invalid bridge record")
        msg = json.loads(line[len(marker):])
        check(set(msg) == {"type", "phase", "position"}
              and msg.get("type") == "position" and msg.get("phase") in ("join", "move")
              and coords(msg.get("position"), 3)
              and dest == {"ms": dest["ms"], "channel": "studev:world:v1", **msg},
              "bridge sender and receiver differ")
        check(exact_number(item["ms"]) and exact_number(dest["ms"]), "missing bridge timestamps")
        tx, rx = inner + item["ms"], origin + dest["ms"]
        check(tx >= inner and tx <= rx + 1 and (not send or tx >= send[-1] and rx >= receive[-1]),
              "noncausal bridge timestamps")
        send.append(tx)
        receive.append(rx)

    keys = [k.get("ms") for k in client["keys"]]
    check(keys and len(keys) == 2 * len(pulses) and all(exact_number(k) and k >= inner for k in keys)
          and keys == sorted(keys), "invalid trusted key clock")
    samples = clock.get("sync", [])
    check(len(samples) == 2 and all(exact_number(m.get(k)) for m in samples
          for k in ("before_ms", "after_ms", "epoch_ms"))
          and 0 <= samples[0]["before_ms"] <= samples[0]["after_ms"]
          <= samples[1]["before_ms"] <= samples[1]["after_ms"]
          and inner <= samples[0]["epoch_ms"] <= samples[1]["epoch_ms"], "invalid clock calibration")
    # A browser observation is bracketed by two host monotonic timestamps.
    # Contract overlap by the uncertainty at each edge; never assume zero latency.
    lo = max(s["epoch_ms"] - s["after_ms"] for s in samples)
    hi = min(s["epoch_ms"] - s["before_ms"] for s in samples)
    aligned = 0 <= hi - lo <= 50
    hosts = [r.get("host_clock") for r in rows]
    check(all(exact_number(t) and t >= 0 for t in hosts) and hosts == sorted(hosts),
          "missing or unordered trace clock")
    spans = [(p.get("start_s"), p.get("settled_s")) for p in pulses]
    check(all(exact_number(a) and exact_number(b) and 0 <= a <= b for a, b in spans),
          "invalid host pulse clock")
    marks = client.get("captures", [])
    check(len(marks) == len(shots) and marks, "missing capture windows")
    windows, overlaps = [], {}
    previous = samples[0]["after_ms"]
    for mark, shot in zip(marks, shots, strict=True):
        check(all(mark.get(k) == shot[k] for k in ("kind", "frame", "sha256")),
              "capture not bound to its PNG")
        start, shutter, end = (mark.get(k) for k in ("pause_ms", "shutter_ms", "end_ms"))
        check(all(exact_number(x) for x in (start, shutter, end))
              and previous <= start <= shutter < end <= samples[1]["before_ms"],
              "invalid or overlapping capture times")
        previous = end
        check(bisect_right(hosts, shutter / 1000) == shot["frame"], "wrong shutter frame")
        window = {"kind": shot["kind"], "stationary_ms": 0, "reason": "unpaired-clocks"}
        windows.append(window)
        if not aligned:
            continue
        # Early settling may include residual motion. Consider the shutter alone
        # if the full stop cannot be proven stationary from independent signals.
        for left in (start, shutter):
            a, b = left + hi, end + lo
            if a >= b:
                continue
            if (any(d <= end + hi and u >= left + lo for d, u in zip(keys[::2], keys[1::2]))
                    or any(d * 1000 <= end and u * 1000 >= left for d, u in spans)):
                window["reason"] = "input"
                continue
            i, j = bisect_right(hosts, left / 1000), bisect_right(hosts, end / 1000)
            if i == 0 or i == j or j == len(rows):
                window["reason"] = "unbracketed-trace"
                continue
            # The first post-window delivery may contain several simulated
            # steps. A batch is one timestamp, never split it at the first row.
            after_batch = bisect_right(hosts, hosts[j])
            if any(any(r["controls"].values()) or r["pos"] != rows[i - 1]["pos"]
                   for r in rows[i - 1:after_batch]):
                window["reason"] = "motion"
                continue
            # Require real samples on both sides, with no intervening send. Count
            # only silence common to sender, receiver and the proven idle stop.
            n = bisect_right(receive, shutter + lo) - 1
            if n < 0 or n + 1 >= len(send) or send[n + 1] < end + hi or receive[n] > shutter + lo:
                window["reason"] = "unbracketed-positions"
                continue
            a = max(a, receive[n], send[n])
            if a < b:
                overlaps.setdefault(n, []).append((a, b))
                window.update(reason="stationary-capture", index=n, stationary_ms=round(b - a, 3))
                break

    gaps = []
    for n, (start, end) in enumerate(zip(receive, receive[1:])):
        elapsed = end - start
        sent_ms = send[n + 1] - send[n]
        distance = dist(events[n]["position"], events[n + 1]["position"])
        if max(elapsed, sent_ms) <= 1000 and distance <= 2 and n not in overlaps:
            continue
        # A moving tail on either side of a still cannot disappear with the still.
        pause = sum(b - a for a, b in overlaps.get(n, ()))
        remaining = max(elapsed, sent_ms) - pause
        before_input = max(0, min(end, send[n + 1], keys[0]) - max(start, send[n]))
        before_input -= sum(max(0, min(b, keys[0]) - a) for a, b in overlaps.get(n, ()))
        review = distance > 2 or remaining > 1000
        gaps.append({"index": n, "received_ms": round(elapsed, 3), "sent_ms": round(sent_ms, 3),
                     "distance_m": round(distance, 4), "stationary_ms": round(pause, 3),
                     "remaining_ms": round(remaining, 3), "before_input_ms": round(before_input, 3),
                     "needs_review": review})
    return {"clock_aligned": aligned, "positions": len(events), "windows": windows, "gaps": gaps}


def verify(pack, receipt, source, policy):
    plan_raw = policy.read_bytes()
    plan = json.loads(plan_raw)
    check(plan.get("schema") == "world-walk-policy/v1" and set(plan.get("routes", {})) == set(ROUTES),
          "independently reviewed five-route policy is required")
    check(plan["routes"]["shops"].get("target") is not None,
          "shops: independently verified endpoint is not configured")
    pack_hash = digest(pack.read_bytes())
    report = json.loads(receipt.read_bytes())
    check(report.get("schema") == "world-walk/v1" and report.get("pass") is True,
          "all five runtime walks must pass")
    check(report.get("validator_sha256") == digest(Path(__file__).read_bytes()),
          "walk must be sealed by its pinned validator")
    check(report.get("pack_sha256") == pack_hash and report.get("source_commit") == source,
          "walks were not run on the exact pack and source")
    check(re.fullmatch(r"[0-9a-f]{40}", source), "full source commit required")
    for pin in ("wasm_sha256", "bridge_sha256"):
        check(re.fullmatch(SHA, report.get(pin, "")), f"missing runtime pin: {pin}")
    check(isinstance(report.get("engine"), str) and report["engine"].strip(), "engine pin absent")
    routes = report.get("routes", {})
    check(set(routes) == set(ROUTES), "all five named walks are required")
    evidence = {"walk-gate.json": receipt.read_bytes(), "walk-policy.json": plan_raw}

    def artifact(key, entry, suffix):
        name = entry["path"]
        check(re.fullmatch(rf"{key}/[A-Za-z0-9][A-Za-z0-9_.-]*", name) and name not in evidence,
              f"{key}: unsafe or duplicate evidence path")
        _, raw = capture(receipt.parent, entry, suffix)
        evidence[name] = raw
        return raw

    for key in ROUTES:
        walk = routes[key]
        prefix = f"{key}: "
        check(walk.get("status") == "PASS", prefix + "start-to-end runtime walk did not pass")
        check(walk.get("pack_sha256") == pack_hash and walk.get("source_commit") == source,
              prefix + "candidate pin differs")
        start, end = walk.get("spawn"), walk.get("end")
        check(coords(start, 3) and hypot(start[0] - SPAWN[0], start[2] - SPAWN[1]) <= .35,
              prefix + "run did not start at the original South Gate spawn")
        check(coords(end, 3), prefix + "invalid end position")
        t = walk.get("target", {})
        approved = plan["routes"][key]
        target = approved["target"]
        check(isinstance(target, dict) and isinstance(approved.get("witnesses"), list)
              and bool(approved["witnesses"]), prefix + "reviewed endpoint/corridor missing")
        check(all(target.get(k) == t.get(k) for k in ("id", "x", "z", "radius_m")),
              prefix + "endpoint differs from reviewed policy")
        radius = target.get("radius_m")
        check(isinstance(t.get("id"), str) and t["id"].strip() and
              isinstance(t.get("evidence"), str) and t["evidence"].strip(),
              prefix + "endpoint has no map ID or field evidence")
        if key in TARGETS:
            check(t["id"] in TARGETS[key], prefix + "wrong destination")
        check(exact_number(radius) and 0 < radius <= 3 and
              exact_number(t.get("x")) and exact_number(t.get("z")) and
              hypot(end[0] - t["x"], end[2] - t["z"]) <= radius,
              prefix + "run did not reach the endpoint")
        distance = walk.get("distance_m")
        check(exact_number(distance) and distance >= 20 and
              distance + .5 >= hypot(end[0] - start[0], end[2] - start[2]),
              prefix + "walk distance does not cover start-to-end")
        frames = walk.get("frames")
        check(type(frames) is int and frames >= 60, prefix + "not enough runtime frames")
        counts = walk.get("counts", {})
        check(all(type(counts.get(k)) is int and counts[k] == 0 for k in FORBIDDEN),
              prefix + "entered water, flew, jumped, teleported, or lost solid support")
        check(all(type(counts.get(k)) is int and 0 <= counts[k] <= frames
                  for k in ("collision", "stalled")), prefix + "collision/stall record missing")
        check(counts["stalled"] == 0, prefix + "sustained stop")
        trace = artifact(key, walk["trace"], ".jsonl")
        rows = verify_trace(trace, frames, start, end, counts, distance, prefix, approved["witnesses"])
        logs = {}
        for kind in ("client", "pulse_log", "raf"):
            logs[kind] = json.loads(artifact(key, walk[kind], ".json"))
        check(isinstance(logs["raf"], list) and bool(logs["raf"]), prefix + "empty RAF log")
        verify_pulses(rows, logs["client"], logs["pulse_log"], prefix)
        kinds = set()
        for shot in walk.get("shots", []):
            kind = shot.get("kind", "")
            check(re.fullmatch(r"[a-z][a-z0-9-]{0,39}", kind) and kind not in kinds,
                  prefix + "missing or duplicate screenshot caption")
            check(type(shot.get("frame")) is int and 0 <= shot["frame"] <= frames,
                  prefix + "screenshot must name its runtime frame")
            raw = artifact(key, shot, ".png")
            check(len(raw) >= 33 and raw.startswith(PNG + b"\x00\x00\x00\x0dIHDR")
                  and min(struct.unpack(">II", raw[16:24])) >= 180
                  and b"IEND" in raw[-12:-4], prefix + "invalid runtime PNG")
            kinds.add(kind)
        check({"start", "end"} <= kinds, prefix + "spawn and arrival screenshots required")
        audit = bridge_summary(rows, logs["client"], logs["pulse_log"], walk["shots"])
        check(audit == logs["client"].get("bridge_audit"), prefix + "wrong capture/position audit")
    return evidence


def seal(pack, receipt, source, output, policy):
    evidence = verify(pack, receipt, source, policy)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as archive:
        for name, raw in sorted(evidence.items()):
            item = zipfile.ZipInfo(name)
            item.external_attr = 0o100644 << 16
            archive.writestr(item, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return {"status": "passed", "pack_sha256": digest(pack.read_bytes()),
            "source_commit": source, "attachment_sha256": digest(output.read_bytes())}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", required=True, type=Path)
    p.add_argument("--walk", required=True, type=Path)
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--policy", required=True, type=Path)
    args = p.parse_args(argv)
    print(json.dumps(seal(args.pack, args.walk, args.source, args.output, args.policy), ensure_ascii=False))


if __name__ == "__main__":
    main()

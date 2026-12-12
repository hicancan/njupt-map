"""Exercise natural South Gate starts in the staged web engine. No navigation API."""

import argparse
import asyncio
import functools
import hashlib
import http.server
import io
import json
import math
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path

import zstandard
from playwright.async_api import Error as BrowserError
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
FLAGS = ("wet", "flight", "jump", "teleport", "collision", "stalled", "unsupported")
ORDER = ("axis", "canteen", "shops")
PROBE = """<!doctype html><meta charset=utf-8><body style="margin:0">
<iframe src="runtime.html" style="width:100vw;height:100vh;border:none"></iframe>
<script>
const channel='studev:world:v1';
window.events=[];window.renderTicks=[];window.positions=[];
requestAnimationFrame(function frame(t){framesLog(t);requestAnimationFrame(frame)});
function framesLog(t){window.renderTicks.push(t)}
addEventListener('message', e=>{
 if(e.origin!==location.origin||e.data?.channel!==channel)return;
 if(['error','player-ready'].includes(e.data.type)) events.push(e.data.type);
 if(e.data.type==='position') positions.push({ms:performance.now(),...e.data});
 if(e.data.type==='ready') e.source.postMessage({channel,type:'launch'},location.origin);
});
</script>"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


class Host(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


def stage(temp, site, pack):
    src = site / "world"
    w = temp / "world"
    w.mkdir()
    release = json.loads((src / "release.json").read_bytes())
    if release["world"] != sha(pack):
        raise ValueError("the staged world is not the specified artifact")
    files = {"world": "world.pack", "engine": "luanti.wasm", "bridge": "bridge.pack"}
    hashes = {}
    for key, filename in files.items():
        source = src / "assets" / release[key]
        dest = w / "assets" / release[key]
        dest.mkdir(parents=True)
        if key == "engine":
            shutil.copytree(source, dest, dirs_exist_ok=True)
        else:
            shutil.copyfile(source / filename, dest / filename)
        hashes[key] = sha(dest / filename)
        if key != "engine" and hashes[key] != release[key]:
            raise ValueError(f"bad {filename}")
    for name in ("release.json", "runtime.html", "runtime.js", "protocol.js", "launch-mode.js"):
        shutil.copyfile(src / name, w / name)
    runtime = w / "runtime.js"
    old = "launcher.addPack('studev_bridge', asset(release.bridge, 'bridge.pack'))];"
    text = runtime.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError("unrecognised launcher; review instrumentation")
    visual = "launcher.overrideConf('viewing_range', '42');"
    text = text.replace("  const packs = [", "  " + visual + "\n  const packs = [")
    runtime.write_text(
        text.replace(old, old[:-2] + ", launcher.addPack('walk', '/world/walk.pack')];"),
        encoding="utf-8",
    )
    (w / "probe.html").write_text(PROBE, encoding="utf-8")
    return {
        "pack_sha256": hashes["world"],
        "wasm_sha256": hashes["engine"],
        "engine": release["engine"],
        "bridge_sha256": hashes["bridge"],
        "runtime_sha256": sha(src / "runtime.js"),
        "launcher_sha256": sha(w / "assets" / release["engine"] / "launcher.js"),
        "viewport": [480, 270],
        "viewing_range": 42,
    }


def mount(w, route):
    lua = (HERE / "observe.lua").read_text(encoding="utf-8").replace("WAYPOINTS", json.dumps(route))
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for name, data in [
            ("mod.conf", b"name = route_probe\ndepends = campus\n"),
            ("init.lua", lua.encode()),
        ]:
            m = tarfile.TarInfo("luanti/worlds/njupt/worldmods/route_probe/" + name)
            m.size = len(data)
            tf.addfile(m, io.BytesIO(data))
    (w / "walk.pack").write_bytes(zstandard.ZstdCompressor().compress(buffer.getvalue()))


def horizontal(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2])


class Trace:
    def __init__(self):
        self.rows = []
        self.distance = self.gap = self.air = self.stationary = self.waiting = 0
        self.anchor = None
        self.errors = []
        self.sweep = []
        self.last_pos_clock = None
        self.elapsed = self.active_gap = 0
        self.start = time.monotonic()

    def receive(self, msg):
        line = msg.text
        if "WALK_BATCH " not in line:
            if "ERROR[" in line or "Luanti exited" in line:
                self.errors.append(line[:250])
            return
        try:
            stamp = time.monotonic() - self.start
            for row in json.loads(line.split("WALK_BATCH ", 1)[1]):
                if row["kind"] == "sweep":
                    self.sweep.append(row)
                else:
                    row["host_clock"] = stamp
                    self.record(row)
        except (ValueError, KeyError, TypeError, ArithmeticError, IndexError) as exc:
            self.errors.append(str(exc))

    def record(self, row):
        if row["frame"] != len(self.rows) + 1:
            raise ValueError("dropped simulation step")
        q, dt, k = row["pos"], row["dt"], row["controls"]
        step = 0 if not self.rows else horizontal(self.rows[-1]["pos"], q)
        row["delta_m"] = step
        sweep, self.sweep = self.sweep, []
        if row["sweep_count"] != len(sweep) or any(
            (s["frame"], s["index"]) != (row["frame"], j) for j, s in enumerate(sweep, 1)
        ):
            raise ValueError("missing sweep sample")
        row["sweep"] = sweep
        row["sweep_unverified"] = any(
            s["wet"] or s["unknown"] or s["support"]["top"] is False for s in sweep
        )
        self.elapsed += dt
        row["clock"] = self.elapsed
        row["key_s"] = dt if k["up"] else 0
        self.active_gap = self.active_gap + dt if k["up"] else 0
        row["w_interval_s"] = self.active_gap
        if step > 0.001:
            self.active_gap = 0
        if self.last_pos_clock is None:
            self.last_pos_clock = row["time"]
        row["gap_s"] = row["time"] - self.last_pos_clock
        if step > 0:
            self.last_pos_clock = row["time"]
        row["pause"] = not any(k.values())
        self.distance += step
        self.gap = max(self.gap, step)
        self.waiting += dt
        row["reported_speed_mps"] = step / self.waiting if self.waiting else 0
        # A large update may follow a delayed local client packet. Record,
        # never re-label it as a commanded teleport or silently approve it.
        row["stale"] = (
            row["gap_s"] > 0.50
            and k["up"]
            and math.hypot(row["velocity"][0], row["velocity"][2]) > 0.1
        )
        row["gap_warning"] = step > 2 or step > 5 * self.waiting + 0.50
        row["teleport"] = False  # joined to actual bridge reports below
        if step > 0:
            self.waiting = 0
        top = row["support"]["top"]
        if top is False:
            row["support"]["top"] = None
        row["unsupported"] = top is False or abs(top - (q[1] + row["player_box"][1])) > 0.17
        self.air = self.air + dt if row["unsupported"] else 0
        row["flight"] = bool(row["free_move"] or self.air > 0.75 and abs(row["velocity"][1]) < 0.1)
        row["jump"] = bool(k["jump"] or row["unsupported"] and row["velocity"][1] > 2)
        slow = math.hypot(row["velocity"][0], row["velocity"][2]) < 0.10
        # A pillar can zero forward motion while leaving a small reported
        # lateral velocity. A repeated client position alone is not a contact.
        vx, _, vz = row["velocity"]
        yaw = row.get("heading", 0)
        forward = -math.sin(yaw) * vx + math.cos(yaw) * vz
        blocked = slow or (row["collision"] and abs(forward) < 0.1)
        if not k["up"] or not blocked:
            self.anchor, self.stationary = None, 0
        elif self.anchor is None or horizontal(self.anchor, q) > 0.1:
            self.anchor, self.stationary = q, 0
        else:
            self.stationary += dt
        row["stalled"] = self.stationary >= 3
        row["collision_boxes"] = row["collision_boxes"] or []
        self.rows.append(row)


async def walk(browser, url, data, out, name):
    ctx = await browser.new_context(viewport={"width": 480, "height": 270}, locale="zh-CN")
    trace = Trace()
    rows = trace.rows
    screenshots = []
    target = data.get("diagnostic_stop", data["target"])
    dest = [target["x"], 0, target["z"]]
    page = await ctx.new_page()
    page.on("console", trace.receive)
    page.on("pageerror", lambda err: trace.errors.append(str(err)))
    pressed = False
    reason = "timeout"
    ticks, positions, keys = [], [], []
    await page.add_init_script("""
        window.walkKeys=[];
        for (const type of ['keydown','keyup']) addEventListener(type, e=>{
          if(!e.repeat) walkKeys.push({type,code:e.code,ms:performance.timeOrigin+performance.now(),trusted:e.isTrusted});
        },true)
    """)

    async def shot(kind):
        path = out / f"{name}-{kind}.png"
        await asyncio.sleep(0.6)
        frame = len(rows)
        await page.screenshot(path=path, timeout=30000)
        screenshots.append({"kind": kind, "path": path.name, "sha256": sha(path), "frame": frame})

    try:
        await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_function("window.events?.length>0", timeout=70000)
        if await page.evaluate("events.includes('error')"):
            raise ValueError("game failed before join")
        until = time.monotonic() + 30
        while not rows and not trace.errors and time.monotonic() < until:
            await asyncio.sleep(0.1)
        if not rows or horizontal(rows[0]["pos"], [48, 0, -829]) > 0.05:
            raise ValueError("missing natural spawn")
        await page.frame_locator("iframe").locator("canvas").focus()
        # Let the first ring of streamed buildings settle before taking the start.
        await asyncio.sleep(8)
        await shot("start")
        await page.keyboard.down("w")
        pressed = True
        start = time.monotonic()
        checkpoint = start
        pauses = [(-654, -643, "approach")]
        if name == "axis":
            pauses.extend(
                [(-544, -532, "grade-2"), (-482, -471, "grade-3"), (-322, -312, "grade-4")]
            )
        while time.monotonic() - start < 650:
            await asyncio.sleep(0.06)
            row = rows[-1]
            if time.monotonic() - checkpoint > 5:
                print(name, len(rows), row["pos"], row["phase"], round(trace.gap, 2), flush=True)
                checkpoint = time.monotonic()
            if trace.errors:
                reason = "engine_error"
                break
            if row["wet"] or row["stalled"] or row["unknown"]:
                reason = "wet" if row["wet"] else "stalled" if row["stalled"] else "unloaded"
                break
            if pauses and name != "shops" and pauses[0][0] < row["pos"][2] < pauses[0][1]:
                await page.keyboard.up("w")
                pressed = False
                await shot(pauses.pop(0)[2])
                await page.keyboard.down("w")
                pressed = True
            if row["final"] and horizontal(row["pos"], dest) < 2.15:
                reason = "reached"
                break
        await page.keyboard.up("w")
        pressed = False
        await asyncio.sleep(1.1)
        await shot("end")
        ticks, positions = await page.evaluate("[window.renderTicks,window.positions]")
        keys = await page.frames[1].evaluate("walkKeys")
        for event in positions:
            if event["phase"] == "teleport":
                nearest = min(rows, key=lambda r: math.dist(event["position"], r["pos"]))
                nearest["teleport"] = True
    except (BrowserError, ValueError, OSError, KeyError, IndexError) as exc:
        trace.errors.append(str(exc)[:300])
    finally:
        if pressed:
            await page.keyboard.up("w")
        await ctx.close()
    trace_path = out / f"{name}.jsonl"
    with trace_path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(
                json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
            )
    tick_path = out / f"{name}-raf.json"
    write(tick_path, ticks)
    client_path = out / f"{name}-client.json"
    write(client_path, {"positions": positions, "keys": keys})
    motion = [r for r in rows if r["controls"]["up"] and r["delta_m"] > 0.001]

    def p95(key):
        return sorted(r[key] for r in motion)[math.ceil(0.95 * len(motion)) - 1] if motion else None

    counts = {key: sum(bool(r[key]) for r in rows) for key in FLAGS}
    if trace.errors:
        reason = "engine_error"
    if reason == "reached":
        if any(counts[k] for k in ("jump", "flight", "teleport", "wet", "stalled")):
            reason = "invalid_motion"
        elif not any(r["controls"]["up"] for r in rows) or any(
            any(v for k, v in r["controls"].items() if k != "up") or r["unknown"] for r in rows
        ):
            reason = "invalid_input_or_unknown"
        elif (
            horizontal(rows[-1]["pos"], dest) > target["radius_m"]
            or rows[-1]["unsupported"]
            or rows[-1]["controls"]["up"]
        ):
            reason = "end_outside_or_unsettled"
        elif (
            trace.gap > 2
            or trace.distance < horizontal(rows[0]["pos"], dest) - target["radius_m"]
            or any(r["sweep_unverified"] or r["unsupported"] or r["gap_warning"] for r in rows)
        ):
            reason = "unreliable_coverage"
        elif (
            not ticks
            or not positions
            or not keys
            or not any(e["phase"] == "move" for e in positions)
            or any(not k["trusted"] or k["code"] != "KeyW" for k in keys)
            or not {"start", "end"}.issubset(shot["kind"] for shot in screenshots)
        ):
            reason = "evidence_incomplete"
    data.update(
        status="PASS" if reason == "reached" else "FAIL",
        reason=reason,
        errors=trace.errors,
        spawn=rows[0]["pos"] if rows else None,
        end=rows[-1]["pos"] if rows else None,
        frames=len(rows),
        distance_m=trace.distance,
        max_gap_m=trace.gap,
        counts=counts,
        shots=screenshots,
        arrived=reason == "reached" and "diagnostic_stop" not in data,
        measured_end_distance_m=horizontal(rows[-1]["pos"], dest) if rows else None,
        trace={"path": trace_path.name, "sha256": sha(trace_path)},
        raf={"path": tick_path.name, "sha256": sha(tick_path)},
        client={"path": client_path.name, "sha256": sha(client_path)},
        p95_gap_m=p95("delta_m"),
        p95_gap_s=p95("gap_s"),
        p95_w_interval_s=p95("w_interval_s"),
        max_w_interval_s=max((r["w_interval_s"] for r in motion), default=None),
        max_gap_s=max((r["gap_s"] for r in motion), default=None),
        controls_up_s=sum(r["key_s"] for r in rows),
        sweep_samples=sum(len(r["sweep"]) for r in rows),
    )
    if reason in (
        "unreliable_coverage",
        "evidence_incomplete",
        "unloaded",
        "timeout",
        "engine_error",
    ):
        data["status"] = "UNVERIFIED"
    print(name, reason, data["end"], counts, trace.errors[:1], flush=True)


async def run(args, temp, srv, gate):
    entries = json.loads(
        await asyncio.to_thread(
            subprocess.check_output,
            ["git", "show", args.source_commit + ":map/layers/entrances.geojson"],
        )
    )
    doors = {f["properties"]["id"]: f["geometry"]["coordinates"] for f in entries["features"]}
    routes = json.loads((HERE / "routes.json").read_bytes())
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=str(args.chrome),
            headless=True,
            args=[
                "--no-sandbox",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
            ],
        )
        try:
            for name in ORDER:
                spec = routes[name]
                target = spec["target"]
                report = {
                    "source_commit": args.source_commit,
                    "pack_sha256": gate["pack_sha256"],
                    "target": target,
                    "status": "UNVERIFIED",
                    "reason": "target_not_signed",
                    "frames": 0,
                    "shots": [],
                }
                gate["routes"][name] = report
                if name == "shops" and target["id"] == "B1-01":
                    report["diagnostic_stop"] = spec["diagnostic_stop"]
                    pts = routes["common"][:2] + spec["points"]
                    if not args.shops_prefix:
                        write(args.out / "gate.json", gate)
                        continue
                else:
                    if name == "shops":
                        if (
                            target["confirmed_by"] not in {"user", "verified_photo"}
                            or not target["evidence"]
                        ):
                            raise ValueError("unconfirmed shopfront")
                        pts = spec["points"]
                    else:
                        if doors[target["id"]] != target["lnglat"]:
                            raise ValueError(
                                "target moved; recheck route against authored entrance"
                            )
                        pts = routes["common"] + spec["points"]
                    if not 0 < target["radius_m"] <= 3 or not pts:
                        raise ValueError("missing verified route or excessive radius")
                report.update(ways=spec["ways"], waypoints=pts)
                mount(temp / "world", pts)
                await walk(
                    browser,
                    f"http://127.0.0.1:{srv.server_port}/world/probe.html",
                    report,
                    args.out,
                    name,
                )
                if "diagnostic_stop" in report:
                    report.update(
                        status="UNVERIFIED",
                        prefix_result=report["reason"],
                        reason="target_not_signed",
                    )
                write(args.out / "gate.json", gate)
        finally:
            await browser.close()
    gate["pass"] = all(gate["routes"][key]["status"] == "PASS" for key in ORDER)
    write(args.out / "gate.json", gate)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for arg in ("site", "chrome", "pack", "out"):
        ap.add_argument("--" + arg, type=Path, required=True)
    ap.add_argument("--source-commit", required=True)
    ap.add_argument(
        "--shops-prefix", action="store_true", help="diagnostic only, never signs the shops line"
    )
    ap.add_argument("--engine", required=True)
    ap.add_argument("--wasm-sha256", required=True)
    ap.add_argument("--bridge-sha256", required=True)
    args = ap.parse_args()
    args.source_commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", args.source_commit + "^{commit}"], text=True
    ).strip()
    args.out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as d:
        temp = Path(d)
        gate = stage(temp, args.site, args.pack)
        if (gate["engine"], gate["wasm_sha256"], gate["bridge_sha256"]) != (
            args.engine,
            args.wasm_sha256,
            args.bridge_sha256,
        ):
            raise ValueError("engine or bridge pin mismatch")
        gate.update(
            schema="world-walk/v1",
            source_commit=args.source_commit,
            routes={},
            observer_sha256=sha(HERE / "observe.lua"),
            routes_sha256=sha(HERE / "routes.json"),
        )
        gate["pass"] = False
        with http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Host, directory=temp)
        ) as srv:
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                asyncio.run(run(args, temp, srv, gate))
            finally:
                srv.shutdown()
                thread.join()
    raise SystemExit(0 if gate["pass"] else 1)

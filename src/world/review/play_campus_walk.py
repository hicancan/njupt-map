"""Run the outdoor itinerary in actual browser Luanti, using W and never teleporting."""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import io
import json
import math
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import threading

from shapely.geometry import LineString
import zstandard

from .capture import Serve
from .postcards import digest, read

LUA = """
local route = core.parse_json([==[%%POINTS%%]==])
local name, next_point, tm = nil, 1, 0
core.register_on_joinplayer(function(p)
  name=p:get_player_name()
  core.set_timeofday(0.5)
end)
core.register_globalstep(function(dt)
  local p = name and core.get_player_by_name(name)
  if not p then return end
  tm=tm+dt
  local pos=p:get_pos()
  local function delta()
    local q=route[next_point]
    if not q then return end
    return q[1]-pos.x, q[2]-pos.z
  end
  local dx,dz=delta()
  while dx and dx*dx+dz*dz < 1.15*1.15 do
    next_point=next_point+1
    dx,dz=delta()
  end
  if dx then
    local heading=math.atan2(-dx,dz)
    local err=(heading-p:get_look_horizontal()+math.pi)%(2*math.pi)-math.pi
    if math.abs(err)>.04 then p:set_look_horizontal(heading) end
  end
  if tm<0.25 then return end
  tm=0
  local c=p:get_player_control()
  print("CAMPUS_WALK "..core.write_json({index=next_point,p=pos,up=c.up,
    time=core.get_us_time()/1000000,jump=c.jump,sneak=c.sneak,finished=not dx}))
end)
"""


def replay_inputs(report):
    points, stops = [], []
    for leg in report["legs"]:
        if len(leg["route_xz"]) < 2:
            raise ValueError("empty route leg")
        # Up to 25 cm simplification, keeping every named stop. Never repath
        # while running; a surface that blocks the player must stay blocked.
        coordinates = LineString(leg["route_xz"]).simplify(.25).coords
        points.extend([[x-.5, z-.5] for x, z in coordinates if not points or points[-1] != [x-.5, z-.5]])
        stops.append({"name": leg["to"], "point_index": len(points)})
    if not points:
        raise ValueError("no planned route")
    gap = math.dist(points[0], report["spawn_xz"])
    if gap > 12:
        raise ValueError(f"first mapped waypoint is {gap:.1f} m from spawn; trace the approach first")
    return points, stops


def overlay(points):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, payload in {
            "mod.conf": b"name = campus_walk_probe\ndepends = campus\n",
            "init.lua": LUA.replace("%%POINTS%%", json.dumps(points, separators=(",", ":"))).encode(),
        }.items():
            entry = tarfile.TarInfo(f"luanti/worlds/njupt/worldmods/campus_walk_probe/{name}")
            entry.size = len(payload)
            t.addfile(entry, io.BytesIO(payload))
    return zstandard.ZstdCompressor().compress(buf.getvalue())


async def play(url, a, stops):
    from playwright.async_api import async_playwright, TimeoutError as BrowserTimeout
    traces, logs, errors = [], [], []

    def onlog(message):
        line = message.text
        logs.append(line)
        if "CAMPUS_WALK " in line:
            traces.append(json.loads(line.split("CAMPUS_WALK ", 1)[1]))
        if "ERROR[" in line or "Luanti exited" in line:
            errors.append(line)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=a.chrome, headless=True,
            args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                  "--ignore-gpu-blocklist"])
        pg = await browser.new_page(viewport={"width": 480, "height": 270})
        pg.on("console", onlog)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        status, spawn = "not_started", None
        try:
            await pg.goto(url, wait_until="domcontentloaded")
            for _ in range(360):
                if traces or errors:
                    break
                await asyncio.sleep(.25)
            if traces and not errors:
                spawn = traces[-1]
                await pg.add_style_tag(content="#settings_button,#coach_mark,#console_button{visibility:hidden!important}")
                await pg.evaluate('document.querySelector("canvas")?.focus()')
                await pg.keyboard.down("w")
                status = "time_budget"
                for _ in range(a.seconds*4):
                    if errors or traces[-1]["finished"]:
                        status = "engine_error" if errors else "goal"
                        break
                    recent = [t for t in traces[-110:] if t["up"] and traces[-1]["time"] - t["time"] <= 13]
                    if len(recent)>3 and recent[-1]["time"]-recent[0]["time"] >= 12:
                        envelope = max(math.hypot(row["p"]["x"]-recent[0]["p"]["x"],
                                                  row["p"]["z"]-recent[0]["p"]["z"]) for row in recent)
                        if envelope < .2:
                            status = "no_progress"
                            break
                    await asyncio.sleep(.25)
                await pg.keyboard.up("w")
            idx = max((t["index"] for t in traces if t["up"]), default=0)
            found = [s["name"] for s in stops if s["point_index"] < idx]
            result = dict(status=status, stops_reached=found, natural_spawn=spawn,
                          last=traces[-1] if traces else None, sample_count=len(traces),
                          real_w_samples=sum(r["up"] for r in traces),
                          jump_or_sneak=any(r["jump"] or r["sneak"] for r in traces),
                          pack_sha256=digest(a.pack), errors=errors, browser=browser.version)
            (a.out/"playthrough.json").write_text(json.dumps(result, ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
            try:
                if traces:
                    await pg.screenshot(path=a.out/"end.png",timeout=30000)
            except BrowserTimeout:
                pass  # retain exact playable trace even if compositor is saturated
            print(json.dumps(result, ensure_ascii=False))
        finally:
            (a.out/"trace.json").write_text(json.dumps(traces)+"\n", encoding="utf-8")
            (a.out/"console.log").write_text("\n".join(logs), encoding="utf-8")
            await browser.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for flag in ("www","pack","route","out"):
        p.add_argument("--"+flag, required=True, type=Path)
    p.add_argument("--chrome", required=True)
    p.add_argument("--seconds", type=int, default=70)
    a=p.parse_args()
    r=read(a.route)
    if digest(a.pack)!=r["pack_sha256"]:
        p.error("route plan belongs to another package")
    points, stops=replay_inputs(r)
    a.out.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        site=Path(tmp)
        (packs,)=a.www.glob("*/packs")
        sub=site/packs.parent.name
        (sub/"packs").mkdir(parents=True)
        for s in a.www.iterdir():
            if s.name!=sub.name:
                (site/s.name).symlink_to(s.resolve())
        for s in packs.parent.iterdir():
            if s.name!="packs":
                (sub/s.name).symlink_to(s.resolve())
        for name in ("base","certs"):
            (sub/"packs"/f"{name}.pack").symlink_to((packs/f"{name}.pack").resolve())
        (sub/"packs/world.pack").symlink_to(a.pack.resolve())
        (sub/"packs/campus_walk_probe.pack").write_bytes(overlay(points))
        handler=functools.partial(Serve,directory=site)
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                asyncio.run(play(f"http://127.0.0.1:{server.server_port}/?go&packs=world,campus_walk_probe&world=/luanti/worlds/njupt&name=reviewer&storage=memory&lang=en",a,stops))
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()

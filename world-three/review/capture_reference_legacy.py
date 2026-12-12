"""Capture a rectified reference pose in a disposable 1.0.26 web fixture."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import threading

from PIL import Image
from playwright.sync_api import sync_playwright
import numpy as np
import zstandard

from reference_camera import legacy_pose, optical_pose, rectify

PACK = "ab8dc0e35cd33a131b1f6cb2ad6cb44d9eab1676db806feb4539263198c16ca6"
SIZE = (1280, 720)
HERE = Path(__file__).resolve().parent
PROBE = """<!doctype html><style>html,body{margin:0;overflow:hidden}
iframe{display:block;width:100vw;height:100vh;border:0}</style><iframe src="runtime.html"></iframe>
<script>window.events=[];addEventListener('message', e=>{
 if(e.origin!==location.origin || e.data?.channel!=='studev:world:v1') return;
 if(['player-ready','error'].includes(e.data.type)) events.push(e.data.type);
 if(e.data.type==='ready') e.source.postMessage({channel:'studev:world:v1',type:'launch'},location.origin);
});</script>"""


def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def stage(source, out, pose):
    release = json.loads((source / "release.json").read_bytes())
    map_pack = source / "assets" / release["world"] / "world.pack"
    if release["world"] != PACK or sha(map_pack) != PACK:
        raise ValueError("expected the unmodified published 1.0.26 world.pack")
    out.mkdir()
    (out / "assets").symlink_to((source / "assets").resolve(), target_is_directory=True)
    for f in ("release.json", "runtime.html", "protocol.js", "launch-mode.js"):
        shutil.copyfile(source / f, out / f)
    before = (source / "runtime.js").read_text()
    ref = "launcher.addPack('studev_bridge', asset(release.bridge, 'bridge.pack'))];"
    if before.count(ref) != 1:
        raise ValueError("unrecognized launcher")
    (out / "runtime.js").write_text(before.replace(
        ref, ref[:-2] + ", launcher.addPack('reference_probe', '/world/reference.pack')];"))
    (out / "probe.html").write_text(PROBE)
    lua = (HERE / "reference_probe.lua").read_text().replace("[==[POSE]==]", "[==[" + json.dumps(pose) + "]==]")
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, blob in [("mod.conf", b"name = reference_probe\ndepends = campus\n"),
                           ("init.lua", lua.encode())]:
            file = tarfile.TarInfo("luanti/worlds/njupt/worldmods/reference_probe/" + name)
            file.size = len(blob)
            tar.addfile(file, io.BytesIO(blob))
    (out / "reference.pack").write_bytes(zstandard.ZstdCompressor().compress(raw.getvalue()))
    return release


class Fixture(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *_):
        pass


def capture(site, profile, out, chrome, fov):
    if not 50 <= fov <= 100:
        raise ValueError("wide capture vertical FOV must be between 50 and 100 degrees")
    requested = {**legacy_pose(profile), "vfov": fov}
    out.mkdir(parents=True, exist_ok=False)
    states, errors = [], []
    with contextlib.ExitStack() as stack:
        lock = stack.enter_context(open("/tmp/p14-world-render.lock", "a"))
        fcntl.flock(lock, fcntl.LOCK_EX)
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        release = stage(site / "world", temp / "world", requested)
        srv = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), partial(Fixture, directory=str(temp))))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        stack.callback(srv.shutdown)
        p = stack.enter_context(sync_playwright())
        b = p.chromium.launch(executable_path=str(chrome), headless=True, args=[
            "--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        stack.callback(b.close)
        page = b.new_page(viewport=dict(width=SIZE[0], height=SIZE[1]), device_scale_factor=1)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def console(m):
            if "REFERENCE_POSE " in m.text:
                states.append(json.loads(m.text.split("REFERENCE_POSE ", 1)[1]))
            if "ERROR[" in m.text or "Luanti exited" in m.text:
                errors.append(m.text)

        page.on("console", console)
        page.goto(f"http://127.0.0.1:{srv.server_port}/world/probe.html", wait_until="domcontentloaded")
        page.wait_for_function("window.events?.includes('player-ready') || window.events?.includes('error')",
                               timeout=90000)
        for _ in range(300):
            if errors or page.evaluate("window.events.includes('error')"):
                break
            if states and states[-1]["time"] > 14:
                break
            page.wait_for_timeout(300)
        if errors or not states or states[-1]["time"] <= 14:
            raise RuntimeError({"errors": errors, "last_pose": states[-1:]})
        row = states[-1]
        pos = row["position"]
        actual = np.array([pos["x"]+.5, pos["y"]+row["eye_height"], -pos["z"]-.5])
        eye_error = float(np.linalg.norm(actual-optical_pose(profile)[0]))
        if eye_error > .02 or abs(row["requested_fov"]-fov) > .001:
            raise ValueError({"eye_miss_m": eye_error, "pose": row})
        raw = out / "wide.png"
        page.screenshot(path=raw, animations="disabled")
        im = Image.open(raw).convert("RGB")
        rect = out / "rectified.png"
        rectify(im, profile, row["yaw"], row["pitch"], fov).save(rect)
        (out / "receipt.json").write_text(json.dumps(
            dict(release=release, requested=requested, source_profile=profile, observed=row, source_viewport=SIZE,
                 eye_error_m=eye_error, wide_sha256=sha(raw), rectified_sha256=sha(rect)), indent=2)+"\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--site", type=Path, required=True)
    a.add_argument("--profile", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--chrome", type=Path, required=True)
    a.add_argument("--fov", type=float, default=88)
    q = a.parse_args()
    capture(q.site, json.loads(q.profile.read_bytes()), q.out, q.chrome, q.fov)

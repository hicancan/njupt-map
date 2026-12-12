"""Exercise the real static page in Chromium without isolation headers or a remote origin."""

import argparse
import contextlib
import fcntl
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright


class LocalFiles(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def capture(directory: Path, camera: str, out: Path, backend: str, chromium: str | None,
            software: bool, crop: bool, bake: str = "on") -> dict:
    manifest = json.loads((directory / "manifest.json").read_bytes())
    cameras = manifest["cameras"]
    pose = cameras[camera] if isinstance(cameras, dict) else next(c for c in cameras if c["id"] == camera)
    w, h = pose["viewport"]
    errors, urls = [], []
    args = []
    if software:
        args = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
        if backend == "webgpu":
            args.extend(["--enable-unsafe-webgpu", "--use-vulkan=swiftshader", "--enable-features=Vulkan"])
    with contextlib.ExitStack() as stack:
        lock = stack.enter_context(open("/tmp/p14-world-render.lock", "a"))
        fcntl.flock(lock, fcntl.LOCK_EX)
        server = stack.enter_context(ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(LocalFiles, directory=str(directory.resolve()))))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        stack.callback(server.shutdown)
        origin = f"http://127.0.0.1:{server.server_port}/"
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(headless=True, executable_path=chromium, args=args)
        stack.callback(browser.close)
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: urls.append(r.url[len(origin):]) if r.url.startswith(origin) else None)
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
            (origin, "data:", "blob:" + origin)) else route.abort())
        response = page.goto(origin + "?" + urlencode({"camera": camera, "backend": backend, "bake": bake}))
        assert all(key not in response.headers for key in (
            "cross-origin-opener-policy", "cross-origin-embedder-policy", "document-isolation-policy"))
        try:
            page.wait_for_function("window.worldThree?.ready || window.worldThree?.failed", timeout=60000)
        except Exception as exc:
            raise RuntimeError({"errors": errors, "requests": urls}) from exc
        report = page.evaluate("window.worldThree")
        if report["failed"] or report["isolated"] or report["sharedArrayBuffer"] != "undefined":
            raise RuntimeError({"result": report, "errors": errors})
        if report["pose"] != pose or (backend != "auto" and report["backend"] != backend):
            raise RuntimeError("Camera or backend was changed")
        x, y, x2, y2 = pose["crop"] if crop else (0, 0, w, h)
        if not 0 <= x < x2 <= w or not 0 <= y < y2 <= h:
            raise ValueError("Crop extends beyond signed viewport")
        out.parent.mkdir(parents=True, exist_ok=True)
        image = page.screenshot(path=out, clip={"x": x, "y": y, "width": x2-x, "height": y2-y})
        report.update(browser=browser.version, software_requested=software,
                      screenshot_sha256=hashlib.sha256(image).hexdigest(), requests=urls,
                      transfer_bytes=page.evaluate("""performance.getEntriesByType('resource')
                          .reduce((s,r) => s+r.transferSize,performance.getEntriesByType('navigation')[0].transferSize)"""))
        if errors:
            raise RuntimeError(errors)
        out.with_suffix(".json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--camera", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", choices=["auto", "webgl2", "webgpu"], default="auto")
    parser.add_argument("--bake", choices=["on", "off", "ao"], default="on")
    parser.add_argument("--chromium", default=os.getenv("CHROME_BIN"))
    parser.add_argument("--software", action="store_true", help="Use testing-only SwiftShader flags")
    parser.add_argument("--crop", action="store_true", help="Use signed crop, without changing the camera")
    print(json.dumps(capture(**vars(parser.parse_args())), sort_keys=True))

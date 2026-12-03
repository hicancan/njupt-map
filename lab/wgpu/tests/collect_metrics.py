"""Combine real browser/native receipts with scene hashes and a frozen-pose pixel comparison."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pack_contract import sections


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "distribution", "browser", "native", "output"):
        ap.add_argument("--" + name, type=Path, required=True)
    for name in ("scene-revision", "renderer-revision"):
        ap.add_argument("--" + name, required=True)
    args = ap.parse_args()
    d = args.browser
    mfile = args.data / "manifest.json"
    m = read(mfile)
    pack = args.data / "twin.pack"
    sections(m, pack.stat().st_size)
    site = read(args.distribution)
    bench, proof, missing, refused = (read(d / f"{name}.json") for name in ("bench", "proof", "missing", "refused"))
    native = read(args.native)
    rows = []
    for index, c in enumerate(m["chunks"]):
        x0, y0, x1, y1 = c["bounds"]
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        rows.append({"chunk": c["id"], "index": index, "center_m": [x, y],
                     "distance_xy_m": math.hypot(x + 40, y + 705)})
    rows.sort(key=lambda c: (c["distance_xy_m"], c["index"]))
    if [r["chunk"] for r in rows] != bench["priority"]:
        raise ValueError("runtime priority differs from a full independent distance sort")
    if not (proof["loaded_chunks"] == [bench["first_detail_chunk"]] and
            native["first_detail_chunk"] == bench["first_detail_chunk"]):
        raise ValueError("visual probe and timed runs did not display the same first chunk")
    if (bench["first_frame_scene_bytes"] != mfile.stat().st_size + m["eager"]["length"] or
        native["first_frame_scene_bytes"] != bench["first_frame_scene_bytes"] or
        bench["first_frame_resource_body_bytes"] != bench["first_frame_scene_bytes"] + site["benchmark_first_route"]["bytes"]):
        raise ValueError("first-screen bodies do not reconcile with the served files")
    for report in (bench, proof, missing, refused, native):
        if (report["first_frame_eager_wire_bytes"] != m["eager"]["length"] or
                report["first_frame_decoded_eager_bytes"] != m["eager"]["raw_length"]):
            raise ValueError("eager wire and decoded byte counts disagree with manifest")
    eager_wire = next(r for r in bench["network"] if r["path"].endswith(".pack"))
    if (eager_wire["status"] != 206 or eager_wire["encoding"] != "identity" or
            eager_wire["length"] != m["eager"]["length"]):
        raise ValueError("first pack response did not transfer the eager wire range")
    filenames = [d / "proof-eager.png", d / "proof-detail.png"]
    with Image.open(filenames[0]) as a, Image.open(filenames[1]) as b:
        first, second = (np.asarray(im.convert("RGB"), dtype=np.int16) for im in (a, b))
    delta = np.abs(first - second).max(2)
    mask = delta > 3
    if not mask.any():
        raise ValueError("first detailed draw produced no separately visible image change")
    ys, xs = np.nonzero(mask)
    visual = {
        "method": "matched camera, time and canvas; interface hidden; after exactly one detail range; comparison run not used for clocks",
        "first_detail_chunk": proof["first_detail_chunk"], "width": first.shape[1], "height": first.shape[0],
        "pixels_changed": int((delta > 0).sum()), "pixels_max_channel_delta_gt3": int(mask.sum()),
        "pixels_max_channel_delta_gt12": int((delta > 12).sum()),
        "changed_bounds_xyxy_inclusive": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
        "eager_png_sha256": digest(filenames[0]), "detail_png_sha256": digest(filenames[1]),
    }
    captures = {}
    for name, b in (("default", bench), ("no_gpu_api", missing), ("adapter_refusal", refused)):
        captures[name] = {k: b[k] for k in ("case", "backend", "requested_variants", "fallback_reasons",
            "first_frame_ms", "first_detail_visible_ms", "first_detail_chunk", "presentation_clock")}
        captures[name]["wasm_responses"] = [r for r in b["network"] if r["path"].endswith(".wasm")]
    summary = {
        "created_utc": datetime.now(timezone.utc).isoformat(), "scene_revision": args.scene_revision,
        "renderer_revision": args.renderer_revision,
        "input": {"manifest_bytes": mfile.stat().st_size, "pack_bytes": pack.stat().st_size,
                  "manifest_sha256": digest(mfile), "pack_sha256": digest(pack),
                  "eager": m["eager"], "palette": m["palette"], "chunks": len(m["chunks"]),
                  "section_bytes": {
                      "eager": {k:m["eager"][k] for k in ("length","raw_length")},
                      "palette": {k:m["palette"][k] for k in ("length","raw_length")},
                      "chunks": [{k:c[k] for k in ("id","length","raw_length")} for c in m["chunks"]],
                  }},
        "web": {k: bench[k] for k in ("browser", "width", "height", "backend", "variant", "requested_variants",
            "presentation_clock", "first_frame_ms", "first_frame_from_js_ms", "first_frame_scene_bytes",
            "first_frame_resource_body_bytes", "first_frame_transfer_bytes", "first_frame_resources",
            "first_frame_eager_wire_bytes", "first_frame_decoded_eager_bytes",
            "first_frame_range_count", "first_detail_visible_ms", "first_detail_after_eager_ms",
            "first_detail_chunk", "first_detail_scene_bytes", "duration_s", "frames", "average_frame_ms",
            "p95_frame_ms", "draw_calls_per_frame", "chunks_at_end", "scene_bytes_at_end", "loaded_chunks",
            "pick", "errors", "exceptions")},
        "native": native, "variants": captures, "fixed_camera_verification": visual,
        "distribution": site,
        "ordering": {"reference_eye_m": [-40, -705, 113], "method": "planar center distance, manifest index breaks ties; view filtered", "ranked": rows},
        "method": [
            "Fresh isolated headless Chrome profile per route. Loopback HTTP identity responses; pack ranges were already compressed by the compiler. HTTP cache disabled; OS and driver caches not flushed.",
            "Web times from navigation; the two initial milestones include GPU completion when supported and two animation frames. No physical panel latency measurement.",
            "First-screen encoded body bytes include the document, scripts, WASM, manifest and eager; transfer bytes are the browser Resource Timing estimate including headers, not packet capture.",
            "Browser orbit samples animation-frame intervals during streaming; native offscreen samples synchronous GPU completion and preloads the rest of the initial frustum before its 30 s orbit.",
            "WebGPU did not expose an adapter model when the backend name ends after a colon. Native Vulkan and fallback ANGLE report their actual adapters.",
            "Default primary was measured once per saved benchmark; fallback cases exercise actual WebGL 2 with controlled missing API / rejected adapter. No handset performance measured.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

"""Build the default small-first website with a separately loaded WebGL 2 fallback."""
import argparse
import gzip
import json
from pathlib import Path
import os
import shutil
import subprocess

from pack_contract import SECTION_LIMIT
from preview_data import bundle

root = Path(__file__).resolve().parent
os.chdir(root)
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--variant", choices=("auto","dual", "webgpu-only"), default="auto")
p.add_argument("--out", type=Path, default=root / "web")
p.add_argument("--wasm-opt", default=os.environ.get("WASM_OPT") or shutil.which("wasm-opt"))
p.add_argument("--wasm-bindgen", default=os.environ.get("WASM_BINDGEN") or shutil.which("wasm-bindgen"))
p.add_argument("--library-only", action="store_true", help="omit the integration demo and benchmark page")
p.add_argument("--renderer-revision", default=None, help="renderer source commit recorded with the measures")
p.add_argument("--scene-root", type=Path, help="pinned twin source checkout for the label index")
p.add_argument("--scene-data", type=Path, help="input directory with manifest and pack from that checkout")
p.add_argument("--scene-revision", default=None, help="source commit recorded with the measures")
p.add_argument("--skip-wasm-opt", action="store_true", help="unoptimized developer build")
p.add_argument("--report", type=Path)
args = p.parse_args()
if not args.skip_wasm_opt and not args.wasm_opt:
    p.error("Install Binaryen wasm-opt, set WASM_OPT, or explicitly choose --skip-wasm-opt.")
if not args.wasm_bindgen:
    p.error("Install wasm-bindgen CLI matching Cargo.lock, or set WASM_BINDGEN.")
if bool(args.scene_root) != bool(args.scene_data):
    p.error("--scene-root and --scene-data are required together.")
dst = args.out.resolve()
dst.mkdir(parents=True, exist_ok=True)

def run(*cmd):
    subprocess.run(list(map(str, cmd)), check=True)

def sized(data):
    return {"bytes": len(data), "gzip": len(gzip.compress(data, compresslevel=9, mtime=0))}

def summary(path):
    return sized(path.read_bytes())

def build(variant):
    flags = ["--no-default-features"] if variant == "webgpu-only" else []
    run("cargo", "build", "--locked", "--profile", "web", "--target", "wasm32-unknown-unknown", "--lib", *flags)
    target = Path(json.loads(subprocess.check_output(["cargo", "metadata", "--no-deps", "--format-version", "1"]))["target_directory"])
    dest = dst / "pkg" / variant
    run(args.wasm_bindgen, "--target", "web", "--no-typescript", "--out-dir", dest,
        target / "wasm32-unknown-unknown/web/twinview.wasm")
    # wgpu 0.20's WebGPU binding predates the varying-slot limit. Translate
    # only this descriptor at our import boundary, not any browser globals.
    loader = dest / "twinview.js"
    s = loader.read_text(encoding="utf-8")
    call = "const ret = arg0.requestDevice(arg1);"
    assert s.count(call) == 1, "bindings changed; review the WebGPU compatibility adapter"
    loader.write_text(s.replace(call, """
                if (!('maxInterStageShaderComponents' in arg0.limits) &&
                    'maxInterStageShaderComponents' in arg1.requiredLimits) {
                    const limits = {...arg1.requiredLimits};
                    delete limits.maxInterStageShaderComponents;
                    limits.maxInterStageShaderVariables = 6;
                    arg1 = {...arg1, requiredLimits: limits};
                }
                const ret = arg0.requestDevice(arg1);"""), encoding="utf-8")

    wasm = dest / "twinview_bg.wasm"
    before = summary(wasm)
    candidates = {"wasm_bindgen": before}
    selected = "wasm_bindgen"
    if args.wasm_opt and not args.skip_wasm_opt:
        paths = {"stripped": wasm.with_name("stripped.wasm"), "oz": wasm.with_name("optimized.wasm")}
        for key, path in paths.items():
            run(args.wasm_opt, *(["-Oz"] if key == "oz" else []),
                "--all-features", "--strip-debug", "--strip-producers", wasm, "-o", path)
            candidates[key] = summary(path)
        # -Oz minimizes raw instruction size, which can produce worse gzip.
        selected = min(paths, key=lambda key: (candidates[key]["gzip"], candidates[key]["bytes"]))
        paths.pop(selected).replace(wasm)
        for path in paths.values():
            path.unlink()
    return {"wasm_candidates": candidates, "selected": selected}
library = ["twinview.js", "runtime.mjs", "pack.mjs", "map.mjs", "camera.mjs", "camera-controller.mjs", "camera-input.mjs"]
demo = ["index.html", "campus.css", "boot.mjs", "app.js", "controls.mjs", "time.mjs"]
metadata = ["package.json", "twinview.d.ts"]
later = ["interface.mjs"]
benchmark = ["benchmark.mjs", "loader.mjs"]
entry = library + ([] if args.library_only else demo)
assets = entry + metadata + ([] if args.library_only else later + benchmark)
for name in assets:
    if dst != root / "web":
        shutil.copyfile(root / "web" / name, dst / name)
variants = ["webgpu-only","dual"] if args.variant == "auto" else [args.variant]
built = {v:build(v) for v in variants}
(dst/"pkg/mode.js").write_text(f"export default '{args.variant}';\n", encoding="utf8")
common = entry + ["pkg/mode.js"]
files = {name:summary(dst/name) for name in assets + ["pkg/mode.js"] + [
    f"pkg/{v}/{f}" for v in variants for f in ("twinview.js","twinview_bg.wasm")]}

def total(names):
    names = tuple(names)
    return {k:sum(files[n][k] for n in names) for k in ("bytes","gzip")}

def front(used):
    return [f for f in files if f in common or any(f.startswith(f"pkg/{v}/") for v in used)]

report = {"mode":args.variant, "variants":built, "files":files,
          "first_route":total(front(variants[:1])), "entire_site":total(files),
          "renderer_revision":args.renderer_revision,"library_only":args.library_only,
          "gzip_method":"individual files, level 9, no headers or cache"}
if not args.library_only:
    bench_common = ["index.html", "campus.css", "boot.mjs", "benchmark.mjs", "loader.mjs", "pack.mjs", "pkg/mode.js"]
    bench_primary = [f for f in files if f.startswith(f"pkg/{variants[0]}/")]
    report["benchmark_first_route"] = total([*bench_common,*bench_primary])
if args.scene_root:
    m, input_summary = bundle(args.scene_root.resolve(),args.scene_data.resolve(),dst/"data")
    manifest = summary(dst/"data"/"manifest.json")
    def segment(span):
        return {"wire_bytes":span["length"],"raw_bytes":span["raw_length"]}
    eager = segment(m["eager"])
    full = input_summary["pack_section_bytes"]
    groups = {"webgpu":variants[:1]}
    if "dual" in variants:
        groups["webgl2"] = ["dual"]
    if args.variant == "auto":
        groups["webgpu_initialization_failure"] = variants
    by_route = {}
    for name,v in groups.items():
        static = total(front(v))
        comp = static["gzip"] + manifest["gzip"]
        raw = static["bytes"] + manifest["bytes"]
        by_route[name] = {
            "variants":v,"shell":total(common),"renderer":total(f for f in front(v) if f not in common),
            "wasm":{k:files[f"pkg/{k}/twinview_bg.wasm"] for k in v},
            "manifest":manifest,"eager":eager,"full_pack":full,
            "first_screen_gzip_shell_identity_range":comp + eager["wire_bytes"],
            "first_screen_identity_range":raw + eager["wire_bytes"],
            "first_screen_gzip_shell_identity_full_pack":comp + full["wire_bytes"],
            "first_screen_identity_full_pack":raw + full["wire_bytes"],
        }
    report["preview"] = {
        "scene_revision":args.scene_revision,"source":input_summary,"routes":by_route,
        "after_first_screen": {"labels_json":summary(dst/"data"/"labels.json"),"interface":total([] if args.library_only else later)},
        "sections":{"eager":eager,"palette":segment(m["palette"]),
                    "chunks":[{"id":c["id"],**segment(c)} for c in m["chunks"]]},
        "full_response_limit_bytes":SECTION_LIMIT,
        "byte_estimates":"pack sizes are exact; first-screen totals exclude headers and caching",
    }
s=json.dumps(report,indent=2)+"\n"
if args.report:
    args.report.write_text(s,encoding="utf8")
print(s,end="")

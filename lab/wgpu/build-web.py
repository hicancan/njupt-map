"""Build the default small-first website with a separately loaded WebGL 2 fallback."""
import argparse
import gzip
import json
from pathlib import Path
import os
import shutil
import subprocess

root = Path(__file__).resolve().parent
os.chdir(root)
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--variant", choices=("auto","dual", "webgpu-only"), default="auto")
p.add_argument("--out", type=Path, default=root / "web")
p.add_argument("--wasm-opt", default=os.environ.get("WASM_OPT") or shutil.which("wasm-opt"))
p.add_argument("--skip-wasm-opt", action="store_true", help="unoptimized developer build")
p.add_argument("--report", type=Path)
args = p.parse_args()
if not args.skip_wasm_opt and not args.wasm_opt:
    p.error("Install Binaryen wasm-opt, set WASM_OPT, or explicitly choose --skip-wasm-opt.")
dst = args.out.resolve()
dst.mkdir(parents=True, exist_ok=True)

def run(*cmd):
    subprocess.run(list(map(str, cmd)), check=True)

def summary(path):
    data = path.read_bytes()
    return {"bytes": len(data), "gzip": len(gzip.compress(data, compresslevel=9, mtime=0))}

def build(variant):
    flags = ["--no-default-features"] if variant == "webgpu-only" else []
    run("cargo", "build", "--locked", "--profile", "web", "--target", "wasm32-unknown-unknown", "--lib", *flags)
    target = Path(json.loads(subprocess.check_output(["cargo", "metadata", "--no-deps", "--format-version", "1"]))["target_directory"])
    dest = dst / "pkg" / variant
    run("wasm-bindgen", "--target", "web", "--no-typescript", "--out-dir", dest,
        target / "wasm32-unknown-unknown/web/campus_render.wasm")
    # wgpu 0.20's WebGPU binding predates the varying-slot limit. Translate
    # only this descriptor at our import boundary, not any browser globals.
    loader = dest / "campus_render.js"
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

    wasm = dest / "campus_render_bg.wasm"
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
for name in ("app.js","index.html","loader.mjs"):
    if dst != root / "web":
        shutil.copyfile(root / "web" / name, dst / name)
variants = ["webgpu-only","dual"] if args.variant == "auto" else [args.variant]
built = {v:build(v) for v in variants}
(dst/"pkg/mode.js").write_text(f"export default '{args.variant}';\n", encoding="utf8")
common = ["app.js","index.html","loader.mjs","pkg/mode.js"]
files = {name:summary(dst/name) for name in common + [
    f"pkg/{v}/{f}" for v in variants for f in ("campus_render.js","campus_render_bg.wasm")]}
def total(names):
    return {k:sum(files[n][k] for n in names) for k in ("bytes","gzip")}
report = {"mode":args.variant, "variants":built, "files":files,
          "first_route":total([f for f in files if f in common or f.startswith(f"pkg/{variants[0]}/")]),
          "entire_site":total(files), "gzip_method":"individual files, level 9, scene excluded"}
s=json.dumps(report,indent=2)+"\n"
if args.report:
    args.report.write_text(s,encoding="utf8")
print(s,end="")

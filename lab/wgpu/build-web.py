"""Build either the default dual renderer or an opt-in WebGPU-only static site."""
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
p.add_argument("--variant", choices=("dual", "webgpu-only"), default="dual")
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

flags = ["--no-default-features"] if args.variant == "webgpu-only" else []
run("cargo", "build", "--locked", "--profile", "web", "--target", "wasm32-unknown-unknown", "--lib", *flags)
target = Path(json.loads(subprocess.check_output(["cargo", "metadata", "--no-deps", "--format-version", "1"]))["target_directory"])
dest = dst / "pkg"
run("wasm-bindgen", "--target", "web", "--no-typescript", "--out-dir", dest,
    target / "wasm32-unknown-unknown/web/campus_render.wasm")
for name in ("app.js", "index.html"):
    if dst != root / "web":
        shutil.copyfile(root / "web" / name, dst / name)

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

def summary(path):
    data = path.read_bytes()
    return {"bytes": len(data), "gzip": len(gzip.compress(data, compresslevel=9, mtime=0))}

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
files = {name: summary(dst / name) for name in
         ("app.js", "index.html", "pkg/campus_render.js", "pkg/campus_render_bg.wasm")}
report = {
    "variant": args.variant,
    "wasm_candidates": candidates, "selected": selected,
    "files": files,
    "static_total": {k: sum(s[k] for s in files.values()) for k in ("bytes", "gzip")},
    "gzip_method": "each file independently, level 9, no scene or manifest",
}
s = json.dumps(report, indent=2) + "\n"
if args.report:
    args.report.write_text(s, encoding="utf-8")
print(s, end="")

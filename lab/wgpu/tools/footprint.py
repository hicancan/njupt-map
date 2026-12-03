"""Compare first-party physical lines and actual Web transfer bytes, excluding scene data."""
import gzip
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
runtime = [
    *(root / "src").rglob("*.rs"),
    *(root / "src").rglob("*.wgsl"),
    *((root / "web").glob("*.js")),
    *((root / "web").glob("*.html")),
    *((root / "web").glob("*.mjs")),
    *((root / "android").rglob("*.java")),
]
support = [
    root / "build-web.py", root / "serve.mjs",
    *(root / "tools").glob("*.py"),
    *(root / "tests").glob("*.*"),
    *(root / "benchmarks").rglob("*.py"),
    *(root / "android").glob("*.py"),
    *(root / "android").glob("*.ps1"),
]


def paths_to_lines(paths):
    return {p.relative_to(root).as_posix(): len(p.read_text(encoding="utf-8").splitlines())
            for p in sorted(paths) if p.is_file()}


source, tools = paths_to_lines(runtime), paths_to_lines(support)
dist = [root / "web" / name for name in
        ("index.html", "app.js", "pkg/campus_render.js", "pkg/campus_render_bg.wasm")]
web = {}
for p in dist:
    data = p.read_bytes()
    web[p.relative_to(root / "web").as_posix()] = {
        "bytes": len(data), "gzip": len(gzip.compress(data, compresslevel=9, mtime=0))
    }
print(json.dumps({
    "unit": "physical source lines; comments and blanks count; manifests, vendor, generated and data excluded",
    "runtime": source, "runtime_total": sum(source.values()),
    "harness_tests_tools": tools, "support_total": sum(tools.values()),
    "web": web,
    "web_total": {k: sum(row[k] for row in web.values()) for k in ("bytes", "gzip")}
}, indent=2))

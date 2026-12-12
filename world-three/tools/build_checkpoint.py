"""Rebuild the two-view static checkpoint from the pinned release and author scripts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from export import compile_model

PILOT = Path(__file__).resolve().parents[1]
ROOT = PILOT.parent
BLENDER = "0dfe9af0f3e67643ecf15327fa5e14e7315f61d1a81afdcafe76a71b1918e2b4"
SITES = {"bookshop": "W1", "library-sw": "P4"}


def sha(path: Path) -> str:
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False,
                               separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")


def build(pack: Path, out: Path, blender: str) -> None:
    executable = shutil.which(blender)
    if executable is None or sha(Path(executable)) != BLENDER:
        raise SystemExit("Expected the pinned Blender 4.3.2 Linux x86-64 executable.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit("Build into an empty directory; stale output isn't eligible.")
    out.mkdir(parents=True, exist_ok=True)
    truth, site = out / "truth", out / "static"
    subprocess.run([sys.executable, str(PILOT / "truth/compile.py"),
                    "--pack", str(pack), "--out", str(truth)], cwd=ROOT, check=True)
    subprocess.run(["node", str(PILOT / "runtime/build.mjs"), str(site)], cwd=ROOT, check=True)
    context = site / "context.json"
    shutil.copyfile(truth / "context.json", context)
    manifest = {"context": {"file": context.name, "sha256": sha(context)}, "cameras": {}, "models": []}
    for area, camera in SITES.items():
        spec_path = truth / f"{area}.json"
        spec = json.loads(spec_path.read_bytes())
        model = site / f"{area}.glb"
        report = compile_model(PILOT / "authors" / f"{area.replace('-', '_')}.py",
                               spec_path, model, executable)
        manifest["models"].append({"file": model.name, "sha256": report["sha256"], "cameras": [camera]})
        manifest["cameras"][camera], = [c for c in spec["cameras"] if c["id"] == camera]
        manifest["source_commit"] = spec["map_commit"]
    save(site / "manifest.json", manifest)
    files = {p.relative_to(site).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size}
             for p in sorted(site.rglob("*")) if p.is_file()}
    save(out / "files.json", files)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--pack", type=Path, required=True)
    args.add_argument("--out", type=Path, required=True)
    args.add_argument("--blender", default="blender")
    options = args.parse_args()
    build(options.pack.resolve(), options.out.resolve(), options.blender)

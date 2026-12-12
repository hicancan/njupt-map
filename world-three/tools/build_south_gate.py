"""Build an isolated, deterministic South Gate regression stage (not a release)."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from export import compile_model

W = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(W/"truth"))
from south_gate import build
from compile import save


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stage(pack, profile, out, with_round_hall=False, with_plaza_paving=False, with_teach1_south=False, with_west_booth=False, with_teach1_west=False, with_teach2_south=False, with_lecture_court=False):
    build(pack, profile, out, round_hall=with_round_hall, plaza_paving=with_plaza_paving, teach1_south=with_teach1_south, west_booth=with_west_booth, teach1_west=with_teach1_west, teach2_south=with_teach2_south, lecture_court=with_lecture_court)
    glb = out/"south-gate.glb"
    compiled = compile_model(W/"authors/south_gate.py", out/"author.json", glb)
    compiled["file"] = glb.name
    dest = out/"stage"
    subprocess.run(["node", str(W/"runtime/build.mjs"), str(dest.resolve())], check=True)
    for path in (glb, out/"context.json"):
        shutil.copyfile(path, dest/path.name)
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
    name = "context.json"
    models = [compiled]
    for enabled, owner, script in ((with_round_hall, "round-hall", "round_hall"),
                                   (with_teach1_south, "teach1-south", "teach1_south"),
                                   (with_teach2_south, "teach2-south", "teach2_south")):
        if not enabled:
            continue
        glb = out/(owner+".glb")
        report = compile_model(W/"authors"/(script+".py"), out/(owner+".json"), glb)
        report["file"] = glb.name
        shutil.copyfile(glb, dest/glb.name)
        models.append(report)
    cameras = {"nmwai":json.loads((out/"camera.json").read_bytes())}
    if with_teach1_west:
        cameras["teach1-west"] = json.loads((out/"west-camera.json").read_bytes())
    if with_teach1_west or with_teach2_south:
        cameras["teach2-south-notch"] = json.loads((out/"teach2-camera.json").read_bytes())
    if with_lecture_court:
        cameras.update(json.loads((out/"lecture-cameras.json").read_bytes()))
    save(dest/"manifest.json", dict(source_commit=source, models=models,
         context=dict(file=name,sha256=digest(dest/name)),
         cameras=cameras,
         # Diagnostic stage retains the existing measured sunlight and shared
         # balanced fill; no appearance-specific sun or exposure change.
         light=dict(sun=[-.751997179205895,.5842485587188282,.30521117951567406],
                    sunIntensity=4.4,skyIntensity=.43,
                    shadowTarget=[56,-12,773],shadowRadius=86)))
    print(json.dumps(models if len(models)>1 else compiled,sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("pack","profile","out"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--with-round-hall", action="store_true")
    p.add_argument("--with-plaza-paving", action="store_true")
    p.add_argument("--with-teach1-south", action="store_true")
    p.add_argument("--with-west-booth", action="store_true")
    p.add_argument("--with-teach1-west", action="store_true")
    p.add_argument("--with-teach2-south", action="store_true")
    p.add_argument("--with-lecture-court", action="store_true")
    stage(**vars(p.parse_args()))

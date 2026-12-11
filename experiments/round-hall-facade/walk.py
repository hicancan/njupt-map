"""Press W both ways on the mapped dry western approach; never claim the bridge."""
from argparse import ArgumentParser
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.audit import read_columns
from src.world.review.camera import sha


def route(h, p):
    layers = load_layers(ROOT, names=("campuses", "ways"))
    road = next(f for f in layers["ways"] if f["properties"]["id"] == "仙林/way/022")
    a, b = np.array(project_local(shape(road["geometry"]), origin_of(layers)).coords[:2])
    axis = (b-a)/np.linalg.norm(b-a)
    # Stay on the first straight asphalt-overlapped mapped segment rather than
    # steering around a blocker or continuing into the lake.
    a, b = a + 1.5*axis, b - 1.5*axis
    pts = np.linspace(a, b, 81)
    xi, zi = np.floor(pts).astype(int).T
    ij = zi-h["z0"], xi-h["x0"]
    if not (np.all(p["building"][ij] == 0) and np.all(p["water"][ij] == -32768)):
        raise ValueError("western approach changed its mapped building/water clearance")
    if not np.all(np.isin(p["surf"][ij], [h["surfaces"].index(k) for k in ("asphalt", "path", "paving")])):
        raise ValueError("western approach no longer follows the mapped dry pavement")
    levels = p["ground"][ij]
    xy = pts-.5
    ylo, yhi = int(levels.min())-2, int(levels.max())+4
    path_a, path_b = [xy[0,0], 0., xy[0,1]], [xy[-1,0], 0., xy[-1,1]]
    mn, mx = np.floor(xy.min(axis=0)).astype(int)-4, np.ceil(xy.max(axis=0)).astype(int)+4
    return dict(ymin=ylo, ymax=yhi, bounds=[*mn.tolist(), *mx.tolist()], points=xy.tolist(),
                walks=[dict(a=path_a,b=path_b),dict(a=path_b,b=path_a)])


def metrics(raw):
    runs = []
    for run in raw["runs"]:
        trace = [r for r in run["rows"] if r["u"]]
        start = run["ready"]["start"]
        if not trace or any(r["sneak"] or r["jump"] for r in run["rows"]):
            raise ValueError("expected real W input without flying or jump")
        q = run["ready"]["heading"]
        cross = max(abs(math.cos(q)*(r["x"]-start["x"])+math.sin(q)*(r["z"]-start["z"])) for r in trace)
        arrived = max(r["station"] for r in trace)
        stop = run["stop"]["y"] - run["stop_support"]["collision_top"]
        runs.append(dict(expected_m=run["expected"], traveled_m=arrived, active_samples=len(trace),
                         lateral_error_m=cross, stop_contact_m=stop,
                         passed=arrived >= run["expected"]-.55 and cross < .65 and abs(stop) < .12))
    return runs


def main():
    p = ArgumentParser(description=__doc__)
    for name in ("pack", "www", "harness", "out"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--chrome", required=True)
    a = p.parse_args()
    spec = importlib.util.spec_from_file_location("input_harness", a.harness)
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)
    cfg = route(*read_columns(a.pack, True))
    a.out.mkdir(parents=True, exist_ok=False)
    raw = harness.measure(a.www, a.pack, a.chrome, cfg, a.out)
    report = dict(engine=raw["profile"]["engine"], browser=raw["browser"], pack_sha256=sha(a.pack),
                  harness_sha256=sha(a.harness), route=cfg["walks"], results=metrics(raw))
    (a.out/"walking.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report))
    if not all(r["passed"] for r in report["results"]):
        raise SystemExit("walk gate did not pass")


if __name__ == "__main__":
    main()

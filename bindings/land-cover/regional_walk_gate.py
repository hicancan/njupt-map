"""Exercise native WalkController with all scene chunks and the three real walk artifacts.

The driver is the frozen QA walk-replay.rs (--line mode): use the same binary
and same normalized site for before and after. Unknown-wet points are drawn
from the physical conflict's maximum-inscribed circle, not manually nudged
until a case passes. Each gets a neighbouring dry control. This fixture
checks two small outdoor lines; it is not an entrance-to-library walkthrough.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import shapely
from shapely.geometry import Point

from regional_pack_gate import partition, physical_refs


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixtures():
    bodies, _, _ = physical_refs()
    mask = partition(bodies)
    out = {}
    for conflict in mask.overlaps:
        if len(set(conflict.levels_m)) == 1:
            continue
        line = shapely.maximum_inscribed_circle(conflict.polygon, .02)
        x,y = line.coords[0]
        wet = Point(x,y)
        if line.length < .65:
            raise ValueError("conflict has no cell wide enough for this 0.35 m walk test")
        dry = min((Point(x+4*dx,y+4*dy) for dx in range(-20,21) for dy in range(-20,21)
                   if (dx or dy) and mask.wet.distance(Point(x+4*dx,y+4*dy))>1.6),
                  key=wet.distance)
        for role,p in (("unknown-wet",wet),("nearby-dry",dry)):
            key = "-".join(x.rsplit("/",1)[-1] for x in conflict.keys)+"-"+role
            out[key] = {"role":role, "line":[[p.x,p.y],[p.x+.35,p.y]],
                        "wet_depth_or_land_clearance_m":round(mask.wet.boundary.distance(p),4),
                        "overlap_inradius_m":round(line.length,4)}
    return out


def run(driver, site, candidate, prior=None):
    fixtures_ = fixtures()
    if not fixtures_:
        raise ValueError("no controls derived")
    variants = (("unmasked",prior),("disjoint",candidate)) if prior else (("disjoint",candidate),)
    out = {"driver_sha256":sha(driver), "artifacts":{f:sha(site/f) for f in
            ("entities.json","model.json","network.json")}, "inputs":fixtures_, "packs":{}, "results":{}}
    for variant, path in variants:
        out["packs"][variant] = sha(path / "twin.pack")
        runs = {}
        for key,obj in fixtures_.items():
            args = [str(driver.resolve()), str(path.resolve()), str(site.resolve()), "--line", json.dumps(obj["line"])]
            r = subprocess.run(args,check=True,text=True,capture_output=True,timeout=60)
            row = json.loads(r.stdout)
            phase = row["phase"] if isinstance(row["phase"],str) else row["phase"]["phase"]
            want = "no_standable_start" if variant == "disjoint" and obj["role"] == "unknown-wet" else "arrived"
            runs[key] = {"phase":phase,"expected":want, "pass":phase==want}
            for prop in ("frames", "travelled_xy_m", "terminal_xy_error_m", "support"):
                if prop in row:
                    runs[key][prop] = row[prop]
        out["results"][variant] = runs
    out["all_pass"] = all(row["pass"] for rows in out["results"].values() for row in rows.values())
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("driver",type=Path)
    p.add_argument("paired_site",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--unmasked-control",type=Path,
                   help="same regional terrain prior to the wet subtraction, NOT the old near-only pack")
    args = p.parse_args()
    report = run(args.driver,args.paired_site,args.candidate,args.unmasked_control)
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    raise SystemExit(0 if report["all_pass"] else 1)

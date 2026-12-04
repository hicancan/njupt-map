"""Read owner-held exterior mark observations; do not emit source images or proposed door coordinates."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from shapely.geometry import shape
from shapely.ops import transform

from src.map.authored import WGS_TO_M

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load(path):
    return json.loads(path.read_bytes())


def nearest(existing, marks):
    """Distance to closest and runner-up per existing record. No one-to-one assignment or snapping."""
    if len(marks) < 2:
        raise ValueError("need two distinct comparable marks for a meaningful margin")
    delta = np.linalg.norm(np.asarray(existing)[:, None, :] - np.asarray(marks), axis=2)
    result = []
    for d in delta:
        first, second, *_ = np.argsort(d, kind="stable")
        result.append(dict(first=int(first),second=int(second),
                           d1_m=round(float(d[first]),2),d2_m=round(float(d[second]),2),
                           d2_minus_d1_m=round(float(d[second]-d[first]),2)))
    return result


def audit(path, root=ROOT):
    options = load(HERE/"exterior-registration.json")
    bundle = load(path)
    if bundle["frame_px"] != options["frame_px"] or set(bundle["views"]) != set(options["views"]):
        raise ValueError("pixel samples from wrong scale or photograph")
    b = options["building"]
    readlayer = lambda name:load(root/"map/layers"/(name+".geojson"))["features"]
    building = next(f for f in readlayer("buildings") if f["properties"]["id"] == b)
    geom = transform(WGS_TO_M, shape(building["geometry"]))
    ring = np.asarray(geom.simplify(.6,preserve_topology=True).exterior.coords[:-1])-geom.bounds[:2]
    order = options["controls"]["end_faces"]
    target = ring[order]
    rows = sorted((f["properties"]["id"],np.asarray(WGS_TO_M(*f["geometry"]["coordinates"][:2]))-geom.bounds[:2])
                  for f in readlayer("entrances") if f["properties"].get("parent")==b)
    result = {key.rsplit("/",1)[-1]: {"existing_id":key, "views":{},
        "verified_visitor_threshold":None,"distance_to_verified_threshold_m":None,
        "alternate_verified_threshold_margin_m":None} for key,_ in rows}
    for name, cells in bundle["views"].items():
        ids=[c["symbol"] for c in cells]
        if len(ids)!=len(set(ids)):
            raise ValueError("duplicate mark")
        pixels=np.asarray([c["px"] for c in cells],dtype=float)
        if pixels.shape!=(len(ids),2) or not np.all((pixels>=0)&(pixels<options["frame_px"])):
            raise ValueError("invalid private exterior samples")
        fit_pixels=np.asarray([options['views'][name][options['observation_order'].index(v)] for v in order])
        t,_,rank,_=np.linalg.lstsq(np.column_stack((fit_pixels,np.ones(len(order)))),target,rcond=None)
        if rank!=3: raise ValueError("invalid exterior fit")
        sites=np.column_stack((pixels,np.ones(len(cells)))) @ t
        for (k,_),d in zip(rows,nearest([xy for _,xy in rows],sites),strict=True):
            result[k.rsplit("/",1)[-1]]["views"][name] = {"nearest_printed_symbol":ids[d.pop("first")],
                "runner_up_printed_symbol":ids[d.pop("second")],**d}
    return {"schema":"campus-entrance-candidate-audit/1","stage":"unverified: do not snap, route or cut an opening",
            "provenance": {"observation_file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                           "model_fit":"four end-face controls; no entry used for fit", "source_scope":"first-storey drawings; no survey"},
            "mapped_entrances":len(rows),"comparable_drawn_symbols_per_view":len(next(iter(bundle["views"].values()))),
            "positively_identified_public_thresholds":0,
            "scope":"d1, d2 and their gap are for three visible external landing/parallel-line symbols. None is a positively identified visitor threshold. These are provisional association measurements, not absolute survey accuracy, doorway coordinates, permissions, or routing edges.",
            "uncertainty":"Same-plan views can repeat a biased location. A nearest-vs-runner-up gap only establishes order if separate bounds on distance errors justify it; the three corner residuals do not establish such a bound.",
            "entrances":result}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private_samples",type=Path)
    vs=p.parse_args()
    print(json.dumps(audit(vs.private_samples),ensure_ascii=False,indent=2))

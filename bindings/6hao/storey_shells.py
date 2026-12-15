"""Fit four common exterior landmarks per photograph; test two street-side corners.

Only scalar quality metrics are published. The sources/crop measurements are
not floor interiors. A common exterior fit is not a line of travel or proof a
bridge, landing or vertical connection exists at a given level.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path

import numpy as np
from shapely.geometry import shape
from shapely.ops import transform

from src.map.authored import WGS_TO_M

m = import_module("bindings.6hao.exterior_registration")
HERE = Path(__file__).resolve().parent
ORDER = [0,1,4,5,2,3]


def audit(upper_receipt, root=HERE.parents[1]):
    content = upper_receipt.read_bytes()
    upper = json.loads(content)
    if upper["schema"] != "schematic-storey-exterior-clicks/1" or upper["ring_landmarks"] != ORDER:
        raise ValueError("unexpected exterior corner convention")
    study = m.read(HERE/"exterior-registration.json")
    inv = m.read(HERE/"source-inventory.json")
    registered_files = {x["file"]:x["floor"] for x in inv["source"]}
    shell = next(x for x in m.read(root/"map/layers/buildings.geojson")["features"]
                 if x["properties"]["id"]==study["building"])
    g = transform(WGS_TO_M,shape(shell["geometry"]))
    ring = np.asarray(g.simplify(.6,preserve_topology=True).exterior.coords[:-1])-g.bounds[:2]
    if len(ring)!=13:
        raise ValueError("mapped exterior changed; reidentify the vertices before reuse")
    target = ring[ORDER]
    rows = list(upper["sources"])
    if any(r["floor"] <= 1 for r in rows):
        raise ValueError("first-storey controls come from existing exterior study")
    for file, pixels in study["views"].items():
        rows.append({"source":file,"floor":1,"frame_px":study["frame_px"],
                     "end_faces_plus_two_street_checks_px":
                         [pixels[study["observation_order"].index(k)] for k in ORDER]})
    seen=set()
    reports={}
    for x in sorted(rows, key=lambda x:(x["floor"],x["source"])):
        key=x["source"]
        if key in seen or registered_files.get(key)!=x["floor"]:
            raise ValueError("missing source binding, repeated view or floor mismatch")
        seen.add(key)
        frame=np.asarray(x["frame_px"])
        p=np.asarray(x["end_faces_plus_two_street_checks_px"],dtype=float)
        if (frame.shape!=(2,) or (frame<=0).any() or p.shape!=(6,2)
                or not np.isfinite(p).all() or (p<0).any() or (p>=frame).any()):
            raise ValueError("invalid frame or outside-frame exterior sample")
        scale, deg, _, apply=m.pixel_similarity(p[:4],target[:4])
        dist=np.linalg.norm(apply(p)-target,axis=1)
        reports[key]={"storey":x["floor"],"frame_width_px":int(frame[0]),
                     "metres_per_frame_px":round(scale,7),
                     "rotation_deg":round(deg,4),
                     "end_face_fit_rms_m":m.metrics(dist,[0,1,2,3])["rms_m"],
                     "held_out_street":m.metrics(dist,[4,5])}
    if seen!=registered_files.keys():
        raise ValueError("all ten source views are required")
    def floor_summary(n):
        subset=[r for r in reports.values() if r["storey"]==n]
        e=np.array([d for r in subset for d in r["held_out_street"]["each_m"]])
        return {"views":len(subset),"withheld_street_checks":len(e),
                "rms_against_shell_m":round(float(np.sqrt(np.mean(e*e))),3),
                "max_against_shell_m":round(float(e.max()),3)}
    return {"schema":"schematic-storey-shell-audit/1","building":study["building"],
            "physical_access_verified":False,"floor_links_inferred_from_overlay":False,
            "upper_receipt":{"filename":upper_receipt.name,"sha256":hashlib.sha256(content).hexdigest()},
            "fit_controls":4,"withheld_checks_per_view":2,"views":reports,
            "storeys":{str(i):floor_summary(i) for i in range(1,6)}}


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("upper_receipt",type=Path)
    print(json.dumps(audit(args.parse_args().upper_receipt),indent=2,ensure_ascii=False))

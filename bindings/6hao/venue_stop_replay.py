"""Replay three ordinary venue positions from owner-held, image-free receipts."""
from __future__ import annotations
import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path

import numpy as np
from shapely.geometry import Point, shape
from shapely.ops import transform

from src.map.authored import WGS_TO_M, load_layers

m=import_module("bindings.6hao.exterior_registration")
HERE=Path(__file__).resolve().parent
NAMES={"medium":"仙林/学科楼中会议室","large":"仙林/学科楼大会议室"}


def run(hall_path, shell_path, meeting_path, root=HERE.parents[1]):
    hall=m.read(hall_path)
    upper=m.read(shell_path)
    meeting=m.read(meeting_path)
    stage1=m.read(HERE/"auditorium-support-audit.json")["private_receipt"]
    shell_binding=m.read(HERE/"storey-shell-audit.json")["upper_receipt"]
    refs=[(hall_path,stage1["sha256"]),(shell_path,shell_binding["sha256"]),
          (meeting_path,"4304f76fdc898a8a39c46afd806679fe061f7f42d469345d6b7111547cc8a901")]
    if any(hashlib.sha256(path.read_bytes()).hexdigest()!=digest for path,digest in refs):
        raise ValueError("wrong or altered source receipt")
    shapes=load_layers(root)
    places={f["properties"]["id"]:f for f in shapes["places"]}
    study=m.read(HERE/"exterior-registration.json")
    b=next(f for f in shapes["buildings"] if f["properties"]["id"]==study["building"])
    geom=transform(WGS_TO_M,shape(b["geometry"]))
    o=np.asarray(geom.bounds[:2])
    target=(np.array(geom.simplify(.6,preserve_topology=True).exterior.coords[:-1])-o)[[0,1,4,5]]
    def project(frame, pixels, marks, crop, screen):
        x,y,w,h=crop
        normalized=([x,y]+np.asarray(marks)*[w,h]/np.array(screen))*frame/np.array([4096,3072])
        return m.pixel_similarity(np.asarray(pixels)[:4],target)[3](normalized)+o
    def compare(pid,view_xy,include_label):
        f=places[pid]
        pairs=np.asarray(view_xy)
        points=([f["geometry"]["coordinates"]] if include_label else [])+[r["threshold"] for r in f["properties"]["corridor_arrivals"]]
        saved=np.asarray([WGS_TO_M(*pt) for pt in points])
        if pairs.shape!=(2,len(saved),2) or not all(geom.covers(Point(p)) for p in pairs.reshape((-1,2))):
            raise ValueError("wrong cardinality or a mark outside the body")
        diff=np.linalg.norm(saved-pairs.mean(axis=0),axis=1)
        return {"door_count":len(f["properties"]["corridor_arrivals"]),
                "cross_view_each_m":[round(float(d),3) for d in np.linalg.norm(pairs[0]-pairs[1],axis=1)],
                "serialized_wgs84_max_delta_m":round(float(diff.max()),4),
                "matches_quantized_author_layer":bool(diff.max()<.01)}
    out={}
    hs=[]
    for f,r in hall["observations"].items():
        hs.append(project(study["frame_px"],study["views"][f],[r["marks_display_px"]["inboard_hall_jamb_midpoint"]],
                          hall["crop_original_px"],r["display_px"]))
    out["仙林/中兴报告厅"]=compare("仙林/中兴报告厅",hs,False)
    for kind,pid in NAMES.items():
        pp=[]
        for s in upper["sources"]:
            if s["floor"]!=2:
                continue
            r=meeting["views"][s["source"]]
            pp.append(project(s["frame_px"],s["end_faces_plus_two_street_checks_px"],
                              [r[kind+"_label"],*r[kind+"_jambs"]],meeting["crop_original_px"],meeting["display_px"]))
        out[pid]=compare(pid,pp,True)
    return out

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    for v in ("hall","upper_shells","meetings"):
        a.add_argument(v,type=Path)
    args=a.parse_args()
    result=run(args.hall,args.upper_shells,args.meetings)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if not all(row["matches_quantized_author_layer"] for row in result.values()):
        raise SystemExit(1)

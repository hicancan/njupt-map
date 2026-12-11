"""Resect ground panoramas from manually identified, georeferenced image controls.

Use withheld objects for diagnostics. A horizontal-only fit never implies eye height,
roll, or pitch. A navigation icon is only a starting guess, never a measured camera.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from math import atan2, degrees
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from .panorama_ground import ROOT, angle, rounded, stats, wrap

# Matrix columns map camera RIGHT, DOWN, FRONT to grid EAST, NORTH, UP.
LEVEL_NORTH = np.array([[1.,0.,0.],[0.,0.,1.],[0.,-1.,0.]])
FACE_YAW = {"f":0., "r":90., "b":180., "l":270.}


def cube_ray(row, width):
    face, (u,v) = row["face"], row["pixel"]
    w = row.get("width",width)
    if not (w>0 and 0 <= u < w and 0 <= v < w):
        raise ValueError("pixel outside cube face")
    # Convention: integer (0,0) denotes the centre of the first source pixel.
    x,y = 2*(u+.5)/w-1, 2*(v+.5)/w-1
    ray = {"f":[x,y,1], "r":[1,y,-x], "b":[-x,y,-1], "l":[-1,y,x],
           "u":[x,-1,y], "d":[x,1,-y]}[face]
    ray = np.array(ray, float)
    return ray/np.linalg.norm(ray)


def orientations(raw, targets, start):
    # Estimate the initial yaw from the circular mean; do not require or infer a north-aligned cube.
    y = np.rad2deg(np.arctan2(*(targets[:,:2]-start[:2]).T))
    a = np.rad2deg(np.arctan2(raw[:,0],raw[:,2]))
    h = np.rad2deg(np.angle(np.mean(np.exp(1j*np.deg2rad(y-a)))))
    return np.array([*start,h,0.,0.])


def basis(params):
    h,p,r = params[3:]
    return (Rotation.from_euler("z",-h,degrees=True).as_matrix() @ LEVEL_NORTH @
            Rotation.from_euler("xz",[p,r],degrees=True).as_matrix())


def yaw_fit(pts, az, mask, start):
    xy = pts[:,:2]
    def signed(p):
        ox,oy = (xy-p[:2]).T
        return wrap(np.rad2deg(np.arctan2(ox,oy))-p[2]-az)
    y0 = np.rad2deg(np.arctan2(*(xy-start[:2]).T)) - az
    h = np.rad2deg(np.angle(np.mean(np.exp(1j*np.deg2rad(y0[mask])))))
    out = least_squares(lambda p:signed(p)[mask], [*start[:2],h],
                        loss="soft_l1",f_scale=1., max_nfev=1500)
    return out, np.abs(signed(out.x))


def project_fit(pts, rays, mask, start):
    def residual(p):
        rel = pts-p[:3]
        pred = rel@basis(p)
        pred /= np.maximum(np.linalg.norm(pred,axis=1,keepdims=True),1e-12)
        return pred-rays
    s = orientations(rays[mask],pts[mask],start)
    # Do not force the camera to the surface or 1.6 m, nor use withheld objects.
    q = least_squares(lambda p:residual(p)[mask].ravel(), s, x_scale=[20,20,8,20,6,6],
                      loss="soft_l1", f_scale=np.deg2rad(1.), max_nfev=2500)
    return q, np.array([angle(a,b) for a,b in zip(rays,residual(q.x)+rays)])


def plumb_basis(verticals, width):
    ns = []
    for v in verticals:
        v1,v2 = [cube_ray({"face":v["face"], "pixel":q}, width) for q in v["pixels"]]
        n = np.cross(v1,v2)
        ns.append(n/np.linalg.norm(n))
    normals = np.asarray(ns)
    fitted = np.asarray([r["role"]=="fit" for r in verticals])
    if fitted.sum()<2 or len(normals)-fitted.sum()<1:
        raise ValueError("two fit shafts and one checked shaft required")
    _,sing,V = np.linalg.svd(normals[fitted])
    if sing[1] < .075:
        raise ValueError("verticals are nearly the same viewing plane")
    up=V[-1]*np.sign(-V[-1,1])
    pr=least_squares(lambda a:basis([0,0,0,0,*a])@up-[0,0,1],[0,0]).x
    deviations=np.rad2deg(np.arcsin(np.clip(np.abs(normals@up),0.,1.)))
    return pr, rounded(deviations[~fitted])


def level_position(config, rays, controls, fit, terrain):
    """Ordered independent stages: vertical vanishing point -> XY/yaw -> eye elevation.

    No mast/plinth height assumed. Grade height is sampled only at referenced verge
    and rock points. Checks report disagreement instead of fitting all vertical ties.
    """
    if terrain is None:
        raise ValueError("terrain required for eye resection")
    pr,verr=plumb_basis(config["verticals"],config["width"])
    level=rays@basis([0,0,0,0,*pr]).T
    a=np.rad2deg(np.arctan2(level[:,0],level[:,1]))
    pts=np.array([o["world_xy_m"] for o in controls])
    q,err=yaw_fit(pts,a,fit,np.array(config["seed_xyz_m"]))
    xy=q.x[:2];h=q.x[2];B=basis([0,0,0,h,*pr])
    ties={}; heights=[]
    for v in config["surface_height_ties"]:
        target=next(c["world_xy_m"] for c in controls if c["feature_id"]==v["feature_id"])
        ray=B@cube_ray(v,config["width"])
        dh=-ray[2]*np.linalg.norm(target-xy)/np.linalg.norm(ray[:2])
        z=float(terrain(*target))+dh
        ties[v["feature_id"]]={"role":v["role"],"z_estimate_m":rounded(z)}
        if v["role"]=="fit": heights.append(z)
    if not heights or sum(t["role"]=="holdout" for t in ties.values())<2:
        raise ValueError("independent vertical checks missing")
    z=float(np.median(heights))
    for v in ties.values():
        v["delta_m"]=rounded(v["z_estimate_m"]-z)
    return q,err,dict(xy_m=rounded(xy),z_m=rounded(z),heading_deg=rounded(
        degrees(atan2(B[0,2],B[1,2]))%360),cube_rdf_to_enu=rounded(B),
        eye_height_above_world_grade_m=rounded(z-terrain(*xy)),
        eye_elevation_ties=ties, plumb_holdout_deg=verr)


def solve(config, terrain=None):
    controls=config["controls"]; start=np.asarray(config["seed_xyz_m"],float)
    width=config["width"]
    rays=np.array([cube_ray(o,width) for o in controls])
    fit=np.array([o["role"]=="fit" for o in controls])
    if any(o["role"] not in ("fit","holdout") for o in controls):
        raise ValueError("ambiguous role")
    method=config["fit_kind"]
    if fit.sum()<4 or (~fit).sum()<2:
        raise ValueError("at least four fitting points and two held-out points required")
    groups=[o["group"] for o in controls]
    if set(g for i,g in enumerate(groups) if fit[i]) & set(g for i,g in enumerate(groups) if not fit[i]):
        # Make per-shaft splits usable as diagnostics, not independent object signoff.
        independence="same_object_points"
    else:
        independence="whole_objects"
    if method=="bearing_xy":
        pts=np.array([o["world_xy_m"] for o in controls],float)
        ang=np.rad2deg(np.arctan2(rays[:,0],rays[:,2]))
        q,err=yaw_fit(pts,ang,fit,start)
        result={"xy_m":rounded(q.x[:2]),"z_m":None,"heading_deg":rounded(q.x[2]%360),
                "cube_rdf_to_enu":None}
    elif method=="levelled_ground":
        q,err,result=level_position(config,rays,controls,fit,terrain)
    elif method=="full_pose":
        pts=np.array([o["world_xyz_m"] for o in controls],float)
        q,err=project_fit(pts,rays,fit,start)
        B=basis(q.x)
        result={"xy_m":rounded(q.x[:2]),"z_m":rounded(q.x[2]),"heading_deg":rounded(
            degrees(atan2(B[0,2],B[1,2]))%360),"cube_rdf_to_enu":rounded(B)}
    else:
        raise ValueError(method)
    status="visual_diagnostic"
    if method=="levelled_ground" and independence=="whole_objects":
        # Working pose for coarse same-view rendering, not a survey or a visual release pass.
        # Keep independent horizontal/elevation checks, and refuse a near-singular geometry.
        v=result["eye_elevation_ties"].values()
        if (np.linalg.matrix_rank(q.jac)==3 and max(err[~fit])<=4.
            and np.sqrt(np.mean(err[~fit]**2))<=2.
            and 0.5<=result["eye_height_above_world_grade_m"]<=2.5
            and max(abs(t["delta_m"]) for t in v if t["role"]=="holdout")<=.3
            and max(result["plumb_holdout_deg"])<=1.):
            status="supported_pose"
    if method=="full_pose" and terrain is not None:
        result["eye_height_above_world_grade_m"]=rounded(result["z_m"]-terrain(*result["xy_m"]))
    return dict(result, scene=config["scene"], fit_kind=method,
                status=status, building_ids=config.get("building_ids",[]),
                holdout_independence=independence,
                fit_angle_deg=stats(err[fit].tolist()), holdout_angle_deg=stats(err[~fit].tolist()),
                residuals=[{"feature":o["feature_id"],"role":o["role"],"group":o["group"],
                            "deg":rounded(v)} for o,v in zip(controls,err)],
                rank=int(np.linalg.matrix_rank(q.jac)),
                limit=config["limit"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--out",type=Path)
    args=p.parse_args(); base=args.root/"bindings/panoramas"
    from .panorama_air import CampusTerrain
    terrain=CampusTerrain(args.root)
    rows={}
    for f in sorted((base/"visual").glob("*.json")):
        cfg=json.loads(f.read_bytes()); row=solve(cfg,terrain)
        if row["scene"] in rows: raise ValueError("duplicate camera control files")
        for name, digest in cfg.get("authored_inputs_sha256",{}).items():
            actual=hashlib.sha256((args.root/name).read_bytes()).hexdigest()
            if actual!=digest: raise ValueError(f"{name} changed; rebind observed scene {row['scene']} before use")
        row["input_sha256"]=hashlib.sha256(f.read_bytes()).hexdigest()
        rows[row["scene"]]=row
    out=args.out or base/"ground-visual.json"
    out.write_text(json.dumps({"schema":"campus-ground-resection/1","scenes":rows},
                              ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for k,v in rows.items():
        print(k, v["xy_m"], v["z_m"],v["heading_deg"],v["holdout_angle_deg"])


if __name__=="__main__":
    main()

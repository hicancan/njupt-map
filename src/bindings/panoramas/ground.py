"""Audit Xianlin panorama camera rays on the authored, world-compatible terrain."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
from itertools import combinations
import json
from math import atan2, cos, degrees, radians, sin
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, least_squares

from src.map.authored import ROOT
EYE_M = 1.6  # a hypothesis about the destination indicated by a navigation icon
MAX_SEPARATION_M = 10.0  # a coarse position screening gate, NOT survey accuracy
MAX_HELD_ANGLE_DEG = 2.0
MAX_SLANT_M = 4000.0


def rounded(x):
    return np.round(x, 5).tolist()


def wrap(deg):
    return (deg + 180.) % 360. - 180.


def direction(heading, ath, atv):
    # Unlike tan(atv), this correctly reverses the horizontal bearing past nadir.
    a, p = radians(heading + ath), radians(atv)
    return np.array([sin(a) * cos(p), cos(a) * cos(p), -sin(p)])


def angle(a, b):
    return degrees(atan2(np.linalg.norm(np.cross(a, b)), np.dot(a, b)))


@dataclass
class Observation:
    source: str
    origin: np.ndarray
    ray: np.ndarray
    hit: np.ndarray
    ath: float
    atv: float


def cast(origin, ray, terrain, eye=EYE_M):
    """First downward terrain crossing. The public links are angular icons, not surveyed points."""
    origin = np.asarray(origin, dtype=float)
    ray = np.asarray(ray, dtype=float)
    if not np.all(np.isfinite([*origin, *ray])) or ray[2] >= -1e-6:
        return None

    def clearance(t):
        xyz = origin + t * ray
        return float(xyz[2] - terrain(*xyz[:2]) - eye)

    if clearance(0.) <= 0:
        return None
    a = 0.
    # Short range sampling brackets the FIRST crossing instead of accepting the
    # far-side root of a ridge. Authored terrain cells are much wider than 4 m.
    step = 4.
    for b in np.arange(step, MAX_SLANT_M + step, step):
        if clearance(b) <= 0:
            return origin + brentq(clearance, a, float(b), xtol=1e-6) * ray
        a = float(b)
    return None


def ground_fit(observations, terrain, eye=EYE_M):
    """Fit ground XY, using chord errors on the unit sphere (wrap- and nadir-safe)."""
    def errors(xy):
        dest = np.array([*xy, float(terrain(*xy)) + eye])
        chords = []
        for obs in observations:
            v = dest - obs.origin
            chords.extend(v / max(np.linalg.norm(v), 1e-9) - obs.ray)
        return np.asarray(chords)

    if len(observations) == 1:
        return observations[0].hit.copy()
    start = np.median([o.hit[:2] for o in observations], axis=0)
    xy = least_squares(errors, start, loss="soft_l1", f_scale=np.deg2rad(2.)).x
    return np.array([*xy, float(terrain(*xy)) + eye])


def stats(vals):
    if not vals:
        return {"n": 0, "median": None, "rms": None, "p90": None, "max": None}
    v = np.array(vals, dtype=float)
    return {"n": len(vals), "median": rounded(np.median(v)),
            "rms": rounded(np.sqrt(np.mean(v*v))), "p90": rounded(np.percentile(v, 90)),
            "max": rounded(max(v))}


def assess(obs, terrain, eye=EYE_M):
    """Require agreement of ALL usable sources; do not silently drop inconvenient rays."""
    rec = {"status": "unlocated", "reason": "no_usable_aerial_ray", "xy_m": None, "z_m": None,
           "heading_deg": None, "heading_status": "unobserved", "building_id": None,
           "cross_ray_separations_m": [], "source_holdouts": []}
    if not obs:
        return rec
    if len({o.source for o in obs}) != len(obs):
        raise ValueError("repeated source is not an independent camera")
    if len(obs) == 1:
        return dict(rec, status="single_ray", reason="no_independent_source")
    sep = [dict(pair=[a.source, b.source], delta=rounded(np.linalg.norm(a.hit[:2]-b.hit[:2])))
           for a, b in combinations(obs, 2)]
    fit = ground_fit(obs, terrain, eye=eye)
    rec.update(cross_ray_separations_m=sep, candidate_xy_m=rounded(fit[:2]),
               candidate_z_m=rounded(fit[2]),
               input_angle_errors_deg=[rounded(angle(o.ray, fit-o.origin)) for o in obs])
    for i, held in enumerate(obs):
        p = ground_fit(obs[:i]+obs[i+1:], terrain, eye=eye)
        rec["source_holdouts"].append({"source": held.source,
                                     "angle_deg": rounded(angle(held.ray, p-held.origin)),
                                     "horizontal_m": rounded(np.linalg.norm(p[:2]-held.hit[:2]))})
    if max(s["delta"] for s in sep) <= MAX_SEPARATION_M and max(
            v["angle_deg"] for v in rec["source_holdouts"]) <= MAX_HELD_ANGLE_DEG:
        return dict(rec, status="position_consistent", reason="coarse_multi_source_agreement",
                    xy_m=rounded(fit[:2]), z_m=rounded(fit[2]))
    return dict(rec, status="inconsistent_rays", reason="source_holdout_or_separation_exceeds_gate")


def heading_from_links(xy, ties):
    """Only yield a provisional ground yaw when distinct known targets independently agree.

    A directed outgoing ground arrow is measured in the source panorama. An incoming arrow
    cannot determine yaw of its target. Never assume target yaw points back to the source.
    """
    ties = {k: (np.asarray(p), a) for k, p, a in ties}
    if len(ties) < 3:
        return None
    dirs = {k: degrees(atan2(*(p-xy))) for k, (p, _) in ties.items() if np.linalg.norm(p-xy) >= 10.}
    if len(dirs) < 3 or max(abs(wrap(a-b)) for a, b in combinations(dirs.values(), 2)) < 30.:
        return None
    angles = {k: wrap(d - ties[k][1]) for k, d in dirs.items()}

    def center(vals):
        return np.rad2deg(np.angle(np.mean(np.exp(1j * np.deg2rad(list(vals)))))) % 360.

    held = {k: abs(wrap(a-center(v for other,v in angles.items() if other!=k))) for k,a in angles.items()}
    if max(held.values()) > 5.:
        return None
    return {"heading_deg": rounded(center(angles.values())), "heading_status": "navigation_link_estimate",
            "heading_held_errors_deg": {k:rounded(v) for k,v in held.items()}}


def build(scenes, aerial, terrain, eye=EYE_M):
    records = {s["scene"]: s for s in scenes if s["campus"] == "仙林"}
    grounds = {k:s for k,s in records.items() if s["view"] == "gro"}
    # krpano scene lookup is case-insensitive; retain the authored spelling as the binding ID.
    # E.g. one archived hotspot targets xl_gro_WE_LOVE_NJUPT while its binding ID is lower-case.
    ids = {name.casefold(): name for name in records}
    if len(ids) != len(records):
        raise ValueError("ambiguous scene IDs after case folding")
    def scene_id(name):
        return ids.get((name or "").casefold())
    hits, evidence = defaultdict(list), defaultdict(list)
    for k,s in records.items():
        if s["view"] != "air":
            continue
        cam = aerial.get(k, {})
        for link in s.get("links", []):
            target = scene_id(link.get("name"))
            if target not in grounds:
                continue
            ath, atv = float(link["ath"]), float(link["atv"])
            row = {"source": k, "ath_deg": ath, "atv_deg": atv}
            evidence[target].append(row)
            if cam.get("status") != "estimated":
                row["status"] = "aerial_pose_unresolved"
                continue
            origin = np.asarray([*cam["xy_m"], cam["z_m"]], dtype=float)
            ray = direction(cam["heading_deg"], ath, atv)
            hit = cast(origin, ray, terrain, eye=eye)
            if hit is None:
                row["status"] = "no_forward_ground_intersection"
                continue
            # Many tour editors place arrows on SURFACES rather than the camera eye.
            # This displacement is a sensitivity check, not a camera error bar.
            surface = cast(origin, ray, terrain, eye=0.)
            row.update(status="hypothesis", xy_m=rounded(hit[:2]), z_m=rounded(hit[2]),
                       foot_vs_eye_xy_m=rounded(np.linalg.norm(hit[:2]-surface[:2])) if surface is not None else None)
            hits[target].append(Observation(k,origin,ray,hit,ath,atv))
    outputs = {k: dict(assess(hits[k], terrain, eye=eye), title=s["title"], rays=evidence[k]) for k,s in grounds.items()}
    for k, row in outputs.items():
        if row["status"] == "unlocated" and not row["rays"]:
            row["reason"] = "no_incoming_aerial_ray"
        if row["status"] == "position_consistent" and len(hits[k]) != len(evidence[k]):
            row.update(status="partial_source_coverage", reason="one_or_more_inputs_have_no_usable_pose",
                       xy_m=None, z_m=None)
        if row["xy_m"] is not None:
            targets = []
            for l in grounds[k].get("links",[]):
                target = scene_id(l.get("name"))
                dest = outputs.get(target, aerial.get(target, {}))
                if dest.get("status") in ("estimated","position_consistent") and dest.get("xy_m") is not None:
                    targets.append((target,dest["xy_m"],float(l["ath"])))
            row.update(heading_from_links(np.asarray(row["xy_m"]), targets) or {})
    return outputs


def summarize(out):
    rows = list(out.values())
    return {"ground_scenes":len(out), "status_counts":dict(sorted(Counter(r["status"] for r in rows).items())),
            "aerial_ground_links":sum(len(r["rays"]) for r in rows),
            "forward_ground_intersections":sum(x["status"]=="hypothesis" for r in rows for x in r["rays"]),
            "ground_headings_estimated":sum(r["heading_deg"] is not None for r in rows),
            "input_ground_reprojection_deg":stats([a for r in rows for a in r.get("input_angle_errors_deg",[])]),
            "source_pair_separation_m":stats([x["delta"] for r in rows for x in r["cross_ray_separations_m"]]),
            "withheld_source_angular_error_deg":stats([x["angle_deg"] for r in rows for x in r["source_holdouts"]]),
            "withheld_source_horizontal_error_m":stats([x["horizontal_m"] for r in rows for x in r["source_holdouts"]])}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--aerial", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    from src.bindings.panoramas.air import CampusTerrain
    catalog = args.root/"observations/panoramas/scenes.json"
    aerial = args.aerial or args.root/"bindings/panoramas/aerial.json"
    scenes = json.loads(catalog.read_bytes())["scenes"]
    terrain = CampusTerrain(args.root)
    out = build(scenes, json.loads(aerial.read_bytes())["scenes"], terrain)
    runtime = args.root/"bindings/panoramas/runtime-reference.json"
    inputs=[catalog,aerial,runtime]
    meta=json.loads(runtime.read_bytes())["scenes"]
    runtime_icons=[]
    for key in sorted(out):
        for icon in meta[key].get("scene_navigation_icons",[]):
            runtime_icons.append({"source":key,**icon,"use":"excluded_editorial_navigation_icon"})
    visual_path=args.root/"bindings/panoramas/ground-visual.json"
    visual=json.loads(visual_path.read_bytes())["scenes"]
    inputs.append(visual_path)
    summary = summarize(out)
    for key, row in out.items():
        v=visual.get(key)
        row["visual_binding"]=f"ground-visual.json#{key}" if v else None
        row["pose_status"]=v["status"] if v else "unresolved"
        row["building_ids"]=v.get("building_ids",[]) if v else []
        # Keep navigation-only fit and actual image resection separate for auditing.
        if v and v["status"]=="supported_pose":
            row["aerial_only_xy_m"]=row["xy_m"]
            row.update(xy_m=v["xy_m"],z_m=v["z_m"],heading_deg=v["heading_deg"],
                       heading_status="image_resection",cube_rdf_to_enu=v["cube_rdf_to_enu"])
            row["visual_vs_aerial_ray_m"]=[rounded(np.linalg.norm(np.asarray(r["xy_m"])-row["xy_m"]))
                                           for r in row["rays"] if r.get("xy_m")]
    summary["visual_pose_status"]=dict(sorted(Counter(r["pose_status"] for r in out.values()).items()))
    summary["runtime_ui_links_excluded"]=len(runtime_icons)
    data = {"schema":"campus-panorama-ground/1",
            "input_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
            "coordinates":"Local EPSG:32650 grid metres east/north of map.authored.origin_of; z above world terrain datum; yaw clockwise grid north",
            "ground_eye_above_grade_m_assumed":EYE_M, "pair_gate_m":MAX_SEPARATION_M,
            "source_holdout_gate_deg":MAX_HELD_ANGLE_DEG,
            "ground_to_ground_links_in_catalog":sum(1 for s in scenes if s["scene"] in out
                                                    for l in s.get("links",[]) if l.get("name") in out),
            "runtime_links":runtime_icons,
            "note":"status describes aerial evidence only; pose_status is the separately observed image pose. Navigation UI links/default views are not physical ground bearings.",
            "summary":summary, "scenes":dict(sorted(out.items()))}
    path = args.out or args.root/"bindings/panoramas/ground.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()

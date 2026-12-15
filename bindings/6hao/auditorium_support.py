"""Check the ordinary public auditorium against the unchanged shell and terrain.

A private click receipt is optional: the grade audit needs the checkout alone.
Never make a routing edge from a stair symbol, a close point, or this diagnostic.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from importlib import import_module
from pathlib import Path

import numpy as np
from shapely.geometry import Point, shape
from shapely.ops import transform

from src.map.authored import WGS_TO_M, project_local, load_layers, origin_of
from src.map.indoor_nav import MAX_GRADE_GAP_M
from src.twin.ground import mapped_terrain

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
pixel_similarity = import_module("bindings.6hao.exterior_registration").pixel_similarity

M = ("outer_vestibule_jamb_midpoint", "inboard_hall_jamb_midpoint", "end_hall_jamb_midpoint",
     "outer_parallel_lines_midpoint")


def grade_audit(root=ROOT):
    study = json.loads((HERE / "exterior-registration.json").read_bytes())
    layers = load_layers(root)
    building_id = study["building"]
    building = next(f for f in layers["buildings"] if f["properties"]["id"] == building_id)
    # Take the actual registry ID, not a coordinate derived from a photo.
    registry = {f["properties"]["id"]: f for f in layers["entrances"] if f["properties"]["parent"] == building_id}
    foyer_entry = next(k for k in registry if k.split("/")[-1] == "02")
    terrain_xy_origin = origin_of(layers)
    local = lambda geom: project_local(geom, terrain_xy_origin)
    local_floor = local(shape(building["geometry"]))
    campus = local(shape(layers["campuses"][0]["geometry"]))
    terrain, _ = mapped_terrain(root / "map", layers, local, campus.buffer(250.))
    if not terrain.active:
        raise ValueError("cannot compare two support heights without mapped terrain")
    pos = local(shape(registry[foyer_entry]["geometry"]))
    floor_min, floor_max = terrain.grade_range(local_floor)
    outside_z = terrain.ground(pos.x, pos.y)
    return {"schema": "public-venue-support-audit/1", "venue":"仙林/中兴报告厅", "level":1,
            "registered_entry":foyer_entry, "number_of_registry_entries":len(registry),
            "footprint_seat_m":round(float(floor_min),6), "footprint_high_m":round(float(floor_max),6),
            "ground_at_registered_entry_m":round(float(outside_z),6),
            "ground_minus_indoor_m":round(float(outside_z-floor_min),6),
            "model_grade_join_limit_m":MAX_GRADE_GAP_M,
            "same_datum_at_grade": bool(abs(outside_z-floor_min)<=MAX_GRADE_GAP_M),
            "registered_point_to_shell_rim_m":round(pos.distance(local_floor.boundary),6),
            "measured_on_site":False}, study, building, registry


def audit(receipt=None, root=ROOT):
    result, study, b, entrances = grade_audit(root)
    if receipt is None:
        return result
    raw = receipt.read_bytes()
    clicks = json.loads(raw)
    if clicks["schema"] != "public-auditorium-mark-receipt/1" or set(clicks["observations"]) != set(study["views"]):
        raise ValueError("expected the two first-storey drawings")
    bbox = np.asarray(clicks["crop_original_px"], dtype=float)
    original = np.asarray(study["original_size_px"], dtype=float)
    if (bbox.shape != (4,) or not np.isfinite(bbox).all() or np.any(bbox[:2]<0) or np.any(bbox[2:]<=0)
            or np.any(bbox[:2]+bbox[2:]>original)):
        raise ValueError("crop outside source")
    shell = transform(WGS_TO_M, shape(b["geometry"]))
    o = np.asarray(shell.bounds[:2])
    ring = np.asarray(shell.simplify(.6, preserve_topology=True).exterior.coords[:-1])-o
    if len(ring)!=13:
        raise ValueError("reidentify the exterior landmarks")
    ends = study["controls"]["end_faces"]
    ix = [study["observation_order"].index(v) for v in ends]
    entry = transform(WGS_TO_M,shape(entrances[result["registered_entry"]]["geometry"]))
    entry_xy = np.array(entry.coords[0])
    output, pts = {}, []
    for name, view in clicks["observations"].items():
        display = np.asarray(view["display_px"],dtype=float)
        marks = view["marks_display_px"]
        p = np.asarray([marks[k] for k in M],dtype=float)
        if (set(marks) != set(M) or display.shape!=(2,) or not np.isfinite(display).all()
                or (display<=0).any() or p.shape != (len(M),2) or not np.isfinite(p).all()
                or (p<0).any() or (p>=display).any()):
            raise ValueError("invalid auditorium marks")
        normalized = (bbox[:2]+p*bbox[2:]/display)*study["frame_px"]/original
        controls = np.asarray(study["views"][name])[ix]
        predicted = pixel_similarity(controls,ring[ends])[3](normalized)+o
        pts.append(predicted)
        def signed_margin(x):
            q = Point(x)
            return round((1 if shell.covers(q) else -1)*shell.boundary.distance(q),3)
        nearest = min(entrances, key=lambda k:Point(predicted[0]).distance(
            transform(WGS_TO_M, shape(entrances[k]["geometry"]))))
        output[name] = {"nearest_registered_to_outer_threshold":nearest,
                       "outer_to_registered_m":round(float(np.linalg.norm(predicted[0]-entry_xy)),3),
                       "shell_margin_at_mark_m":{k:signed_margin(q) for k,q in zip(M,predicted,strict=True)},
                       "outer_to_inboard_m":round(float(np.linalg.norm(predicted[0]-predicted[1])),3)}
    result.update(private_receipt={"filename":receipt.name,"sha256":hashlib.sha256(raw).hexdigest()},
                  schematic_views=output,
                  separation_between_fitted_views_m={k:round(float(d),3) for k,d in
                            zip(M,np.linalg.norm(pts[0]-pts[1],axis=1),strict=True)},
                  published_route=False)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("click_receipt", type=Path, nargs="?")
    print(json.dumps(audit(p.parse_args().click_receipt),indent=2,ensure_ascii=False))

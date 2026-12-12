"""Freeze the mapped Teach2 /04 exterior for a downstream controller run."""
from __future__ import annotations

import argparse
from math import atan, degrees, hypot
import json
from pathlib import Path
import sys

import numpy as np
import shapely as sh
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import substring

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"truth"))

from build_south_gate import digest
from compile import save
from south_gate import GateScene, LOCKED_PROFILE_SHA256


ASSET_SOURCE = "2a1da50e2edb43cd1457cdd961f7e654a138fbe5"
PACK_SHA256 = "ab8dc0e35cd33a131b1f6cb2ad6cb44d9eab1676db806feb4539263198c16ca6"
ENTRANCE = "仙林/教2/entrance/04"
WAYS = ("仙林/way/1246", "仙林/way/3986")
# This is an audit strip, not a claim about the production character dimensions.
RADIUS_M = .35
BODY_M = 2.0
STOP_M = 2.0


def approach(scene):
    door = scene.polygon(scene.lookup("entrances", ENTRANCE))
    first, last = [scene.polygon(scene.lookup("ways", key)) for key in WAYS]
    end = Point(last.coords[-1])
    if end.distance(door) > .001:
        last = sh.reverse(last)
    if Point(last.coords[-1]).distance(door) > .001:
        raise ValueError("approach connector does not end at the registered door")
    if Point(first.coords[0]).distance(Point(last.coords[0])) < .001:
        first = sh.reverse(first)
    if Point(first.coords[-1]).distance(Point(last.coords[0])) > .001:
        raise ValueError("mapped exterior ways are disconnected")
    # Do not give a controller the unverified threshold as a target.
    if last.length <= STOP_M:
        raise ValueError("exterior stop falls before the connector")
    approach = substring(last,0,last.length-STOP_M)
    route = LineString([*first.coords,*list(approach.coords)[1:]])
    return route, door


def terrain_triangles(context, band):
    points = np.asarray(context["positions_enu"]).reshape(-1,3)
    for group in context["groups"]:
        if group["id"] == "water":
            continue
        count = group["ground_triangles"]
        for row in np.asarray(group["indices"][:3*count],dtype=int).reshape(-1,3):
            tri = points[row]
            overlap = Polygon(tri[:,:2]).intersection(band)
            if overlap.area:
                normal = np.cross(tri[1]-tri[0],tri[2]-tri[0])
                if abs(normal[2]) <= 1e-10:
                    raise ValueError("flat projection of a vertical terrain triangle")
                yield group["id"], overlap, tri[0], normal


def audit_walk_strip(scene, context, collision, route):
    band = route.buffer(RADIUS_M,quad_segs=16)
    pieces = list(terrain_triangles(context,band))
    dry = sh.union_all([poly for _,poly,_,_ in pieces])
    uncovered = band.difference(dry).area
    if uncovered > 1.e-6:
        raise ValueError(f"route footprint has {uncovered:.6f} m² of unsupported ground")
    wet = [scene.polygon(f) for f in scene.layers["waters"] if f.get("geometry")]
    if any(p.intersects(band) for p in wet):
        raise ValueError("route footprint touches registered water")
    # A linear TIN attains extrema at the vertices of each clipped polygon.
    def up(p, anchor, normal):
        return float(anchor[2] - np.dot(np.subtract(p,anchor[:2]),normal[:2])/normal[2])

    heights, slopes = [], []
    profile_hits = {}
    for _,poly,anchor,normal in pieces:
        heights.extend(up(p,anchor,normal) for p in sh.get_coordinates(poly))
        slopes.append(degrees(atan(hypot(*normal[:2])/abs(normal[2]))))
        for q in sh.get_coordinates(poly.intersection(route)):
            t = round(route.project(Point(q)), 6)
            profile_hits.setdefault(t,[]).append(up(q,anchor,normal))
    seam_discrepancy = max(max(h)-min(h) for h in profile_hits.values())
    if seam_discrepancy > .001:
        raise ValueError("noncontinuous ground along the exterior route")
    top = max(heights)
    lo = min(heights)
    suspects = []
    for v in collision["volumes"]:
        if v["top_m"] > lo and v["bottom_m"] < top+BODY_M:
            suspects.append((v["entity_id"],shape(v["plan"])))
    # The diagnostic collision file describes gate components, not all campus
    # buildings. Include building truth and harden the approach outside the door.
    for f in scene.layers["buildings"]:
        if f.get("geometry"):
            suspects.append((f["properties"]["id"],scene.polygon(f)))
    # Include formed walls/caps that extend outside the building-layer proxy.
    for f in scene.layers["building_forms"]:
        plan = scene.polygon(f)
        if not plan.dwithin(route, 5.):
            continue
        q = f["properties"]
        seat = scene.seat(q["building"])
        if seat+q["top"] > lo and seat+q["base"] < top+BODY_M:
            suspects.append((q["id"],plan))
    # Register tree centres as potential static obstructions with a conservative
    # collar; this is not a measurement of live trunk geometry.
    for tree in context["trees"]:
        suspects.append((tree["source_id"],Point(tree["position_enu"][:2]).buffer(.25)))
    blocked = sorted({key for key,plan in suspects if plan.intersects(band)})
    if blocked:
        raise ValueError(f"route footprint overlaps mapped obstruction: {blocked}")

    def at(p):
        matches = [up(p,anchor,normal) for _,poly,anchor,normal in pieces
                   if poly.covers(Point(p))]
        if not matches or max(matches)-min(matches) > .001:
            raise ValueError("route waypoint has no unique emitted ground support")
        e,n = p
        return [round(e,6), round(matches[0],6), round(-n,6)]

    waypoints = [at(p) for p in route.coords]
    materials = sorted({material for material,*_ in pieces})
    centerline_materials = {key:round(sh.union_all([poly.intersection(route)
                        for mat,poly,*_ in pieces if key == mat]).length,6) for key in materials}
    clearance, nearest = min((route.distance(plan),key) for key,plan in suspects)
    return dict(axis="east/up/south", units="m", length_m=round(route.length,6),
                waypoints_eus=waypoints, audit_radius_m=RADIUS_M, audit_body_m=BODY_M,
                surface_materials=materials, centerline_material_length_m=centerline_materials,
                support_triangles=len(pieces), support_uncovered_m2=round(uncovered,9),
                support_height_min_max_m= [round(lo,6),round(top,6)],
                max_support_slope_deg=round(max(slopes),6),
                max_centerline_seam_step_m=round(seam_discrepancy,6),
                centerline_profile_m=[[t,round(values[0],6)] for t,values in sorted(profile_hits.items())],
                min_plan_clearance_to_modelled_obstruction_m=round(clearance,6),
                nearest_modelled_obstruction=nearest,
                analytic_only=True)


def audit(scene, context, collision):
    route, door = approach(scene)
    return dict(schema="world-three-teach2-exterior-qa/v1",
                route_ids=list(WAYS), entrance=ENTRANCE,
                terminal_state="exterior only; threshold and passage unverified",
                stop_before_entrance_m=STOP_M,
                exterior_joint_en=[round(q,6) for q in route.coords[1]],
                target_only_door_en=[round(door.x,6),round(door.y,6)],
                **audit_walk_strip(scene, context, collision, route))


def lock(pack, profile, build, out):
    if digest(pack) != PACK_SHA256 or digest(profile) != LOCKED_PROFILE_SHA256:
        raise ValueError("build input differs from the frozen world pack or framing")
    scene = GateScene(pack)
    stage = build/"stage"
    manifest = json.loads((stage/"manifest.json").read_bytes())
    if manifest["source_commit"] != ASSET_SOURCE:
        raise ValueError("scene source differs from the frozen exterior stage")
    ctx = stage/"context.json"
    collision = build/"collision.json"
    if manifest["context"] != dict(file=ctx.name,sha256=digest(ctx)):
        raise ValueError("wrong visual context hash")
    sources = {p.relative_to(stage).as_posix(): dict(sha256=digest(p),bytes=p.stat().st_size)
               for p in sorted(stage.rglob("*")) if p.is_file()}
    declared = {m["file"]:m["sha256"] for m in manifest["models"]}
    if "teach2-south.glb" not in declared or any(sources[k]["sha256"] != v for k,v in declared.items()):
        raise ValueError("stage model differs from manifest")
    result = audit(scene,json.loads(ctx.read_bytes()),json.loads(collision.read_bytes()))
    result["asset_lock"] = dict(source_commit=manifest["source_commit"], pack_sha256=PACK_SHA256,
        profile_sha256=LOCKED_PROFILE_SHA256, collision_sha256=digest(collision), stage_files=sources,
        scope="isolated M1 exterior fixture; no product controller or solar candidate")
    out.parent.mkdir(exist_ok=True,parents=True)
    save(out,result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pack","profile","build","out"):
        parser.add_argument(f"--{name}",required=True,type=Path)
    lock(**vars(parser.parse_args()))

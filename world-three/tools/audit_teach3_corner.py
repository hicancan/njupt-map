"""Measure the Teach3 outdoor junction in the unchanged lecture-court stage."""
import argparse
import json
from pathlib import Path
import shutil

from shapely.geometry import LineString, Point

from audit_teach2_approach import GateScene, PACK_SHA256, audit_walk_strip, digest, save
from lecture_court import station, trace

TEACH3 = "仙林/教3"
ENTRANCE = TEACH3 + "/entrance/01"
SPUR = "仙林/way/3968"
BRANCH = "仙林/way/1263"
EAST_WAY = "仙林/way/1264"


def corner(scene):
    whole, _, _, _ = trace(scene)
    fork = Point(whole.coords[-1])
    cross = scene.polygon(scene.lookup("ways", BRANCH))
    pts = list(cross.coords)
    if Point(pts[-1]).equals(fork):
        pts.reverse()
    if not Point(pts[0]).equals(fork):
        raise ValueError("1263 must start at the existing 4061 fork")
    junction = Point(pts[-1])
    cross = LineString(pts)
    spur = scene.polygon(scene.lookup("ways", SPUR))
    door = scene.polygon(scene.lookup("entrances", ENTRANCE))
    east = scene.polygon(scene.lookup("ways", EAST_WAY))
    def endpoints(line):
        return {tuple(line.coords[0]), tuple(line.coords[-1])}

    if endpoints(spur) != {junction.coords[0], door.coords[0]}:
        raise ValueError("3968 does not join 1263 and registered Teach3 /01")
    if junction.coords[0] not in endpoints(east):
        raise ValueError("Teach3 outdoor junction does not join 1264")
    if any(scene.lookup("ways", key)["properties"]["kind"] != "pedestrian"
           for key in (BRANCH, EAST_WAY)):
        raise ValueError("outdoor way label changed")
    if scene.lookup("ways", SPUR)["properties"]["kind"] != "entrance":
        raise ValueError("3968 no longer labelled as an entrance")
    return cross, junction, spur, door, east


def measure(pack, build, receipt, view_stage):
    if digest(pack) != PACK_SHA256:
        raise ValueError("wrong frozen map package")
    stage = build / "stage"
    baseline = json.loads(receipt.read_bytes())
    actual = {p.relative_to(stage).as_posix(): digest(p)
              for p in sorted(stage.rglob("*")) if p.is_file()}
    collision_file = build / "collision.json"
    if (baseline["schema"] != "world-three-lecture-court-qa/v1"
        or actual != baseline["stage_files"]
        or digest(collision_file) != baseline["input_sha256"]["collision"]):
        raise ValueError("expected unchanged lecture-court fixture")
    manifest = json.loads((stage / "manifest.json").read_bytes())
    context = json.loads((stage / "context.json").read_bytes())
    collision = json.loads(collision_file.read_bytes())
    scene = GateScene(pack)
    cross, junction, spur, door, east = corner(scene)
    owner = scene.lookup("buildings", TEACH3)
    props = owner["properties"]
    footprint = scene.polygon(owner)
    if TEACH3 not in context["proxies"]:
        raise ValueError("Teach3 is not rendered as the existing map proxy")
    forms = []
    spur = LineString([junction.coords[0], door.coords[0]])
    for f in scene.layers["building_forms"]:
        p = f["properties"]
        if p["building"] != TEACH3:
            continue
        shape = scene.polygon(f)
        overlap = spur.intersection(shape)
        forms.append(dict(id=p["id"], range_m=[p["base"],p["top"]],
                          area_m2=round(shape.area,6),
                          junction_clearance_m=round(shape.distance(junction),6),
                          first_spur_overlap_m=round(junction.distance(overlap),6)
                          if not overlap.is_empty else None))
    forms.sort(key=lambda x:x["id"])
    if not forms or footprint.covers(junction) or min(f["junction_clearance_m"] for f in forms) <= 0:
        raise ValueError("expected an outdoor stop near existing formed mass")

    west = audit_walk_strip(scene, context, collision, cross)
    east_side = audit_walk_strip(scene, context, collision, east)
    a = cross.coords[0]
    b = junction.coords[0]
    from_east = [p for p in east.coords if p != b][0]
    east_index = list(east.coords).index(from_east)
    from_east_y = east_side["waypoints_eus"][east_index][1]
    cameras = {
        "teach3-from-court": station("teach3-from-court", a, door.coords[0],
                                   lambda *_: west["waypoints_eus"][0][1]),
        "teach3-from-east": station("teach3-from-east", from_east, door.coords[0],
                                  lambda *_: from_east_y),
    }
    # Do not alter the signed fixture. Only the copied viewer manifest changes.
    shutil.copytree(stage, view_stage)
    manifest["cameras"].update(cameras)
    save(view_stage / "manifest.json", manifest)
    return dict(schema="world-three-teach3-outdoor-qa/v1", source_stage=manifest["source_commit"],
                pack_sha256=PACK_SHA256, stage_files=actual,
                prior_receipt_sha256=digest(receipt), cameras=cameras,
                route_scope="1263 is the reverse of the existing last segment, not new mileage",
                route=west, east_side=east_side, entrance=ENTRANCE, excluded_spur=SPUR,
                junction_to_door_m=round(junction.distance(door),6),
                spur_length_m=round(spur.length,6),
                junction_to_building_footprint_m=round(footprint.distance(junction),6),
                building=dict(entity=TEACH3, levels=props["levels"],
                              storeys_m=props["storey_heights_m"], forms=forms,
                              proxy_height_m=props["height_m"], seat_m=scene.seat(TEACH3),
                              scope="map proxy, not a verified facade or entrance"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("pack","build","receipt","view-stage","out"):
        p.add_argument("--"+key, type=Path, required=True)
    args = vars(p.parse_args())
    out = args.pop("out")
    save(out, measure(**args))

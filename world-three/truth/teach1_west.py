"""West approach checkpoints on registered routes; no photo-pose or door claim."""
import json
from math import ceil, hypot

from shapely.geometry import LineString

from compile import ROOT


ROUTE_IDS = (
    "072", "1232", "1233", "1241", "1242", "1243", "1244", "1245", "1246", "3986"
)


def recipe():
    return json.loads((ROOT/"world-three/authors/teach1_west.json").read_bytes())


def west_spans(body, minimum):
    coords = list(body.exterior.coords)
    return {(a,b) for a,b in zip(coords,coords[1:])
            if a[1]-b[1]>minimum and max(a[0],b[0]) < body.bounds[0]+3}


def route(scene, support=None):
    edges = [scene.polygon(scene.lookup("ways", f"仙林/way/{key}")) for key in ROUTE_IDS]
    # Start at the western end of the Teach1 spur: do not backtrack from the
    # building wall or claim a finish through an unverified door.
    pts = [edges[0].coords[0]]
    for g in edges[1:]:
        q = list(g.coords)
        if hypot(q[-1][0]-pts[-1][0], q[-1][1]-pts[-1][1]) < .001:
            q.reverse()
        if hypot(q[0][0]-pts[-1][0], q[0][1]-pts[-1][1]) > .001:
            raise ValueError("western stage route has a disconnected source edge")
        pts.extend(q[1:])
    g = LineString(pts)
    wet = [scene.polygon(f) for f in scene.layers["waters"] if f.get("geometry")]
    # The last source edge is a connector. Stop 2 m short of the registered
    # Teach2 point: a topological approach is not proof of a passable entrance.
    if any(p.intersects(g) for p in wet) or g.length <= 2:
        raise ValueError("west route cannot use the registered dry approach")
    road_length = g.length-2
    stations = ceil(road_length/.5)
    levels = [support(*g.interpolate(road_length*i/stations).coords[0])
              for i in range(stations+1)] if support else []
    return dict(start_en=list(pts[0]), stop_en=list(g.interpolate(road_length).coords[0]),
                route_edge_ids=[f"仙林/way/{key}" for key in ROUTE_IDS[1:]],
                length_to_stop_m=round(road_length,3), finish_offset_m=2,
                ground_samples=len(levels), sample_spacing_m=round(road_length/stations,3),
                ground_min_max_m=[min(levels),max(levels)] if levels else None,
                check="map topology only; no collision walk or claimed open door")


def west_camera(scene, support):
    setup = recipe()
    way = scene.polygon(scene.lookup("ways",setup["station_way"]))
    e,n = way.interpolate(setup["station_from_west_m"]).coords[0]
    att = support(e,n)
    # Aim at the middle of the west hull, not at an assumed observed doorway.
    body = scene.polygon(scene.lookup("buildings", setup["owner"]))
    target_e, south, _, north = body.bounds
    return dict(id="teach1-west", position=[e,att+1.62,-n],
                target=[target_e,att+6.1,-(south+north)/2], near=.1, far=120,
                viewport=[960,540], vfov=65, crop=[0,0,960,540])

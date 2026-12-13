"""Compare exact-node pedestrian connectivity with an explicitly hypothetical snap."""
from __future__ import annotations

import argparse
from collections import defaultdict
from heapq import heappop, heappush
from math import dist
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import substring, unary_union

from audit_teach2_approach import GateScene, PACK_SHA256, digest, save
from lecture_court import trace

PEDESTRIAN_KINDS = frozenset({"path","footway","pedestrian","curated_path","crossing","steps"})
OVERLAY = "仙林/way/070"
SERVICE_WIDTH_M = 5.
MAX_DIAGNOSTIC_SNAP_M = .01


def graph(features, split=None):
    """Share exact stored vertices only; do not node crossings or snap endpoints."""
    edges = defaultdict(list)
    for key,kind,coords in features:
        for i,(u,v) in enumerate(zip(coords,coords[1:])):
            points = (u,split[2],v) if split and (key,i) == split[:2] else (u,v)
            for a,b in zip(points,points[1:]):
                if a == b:
                    continue
                length = dist(a,b)
                edges[a].append((b,length,key,kind))
                edges[b].append((a,length,key,kind))
    return edges


def shortest(edges, start, finish):
    costs, parent, queue = {start:0.}, {}, [(0.,start)]
    if not (start in edges and finish in edges):
        return None
    while queue:
        cost,a = heappop(queue)
        if cost != costs[a]:
            continue
        if a == finish:
            nodes, keys = [a], []
            while a != start:
                a,key = parent[a]
                nodes.append(a)
                if not keys or keys[-1] != key:
                    keys.append(key)
            return dict(length_m=round(cost,6), way_ids=keys[::-1], coordinates_en=nodes[::-1])
        for b,length,key,_ in sorted(edges[a]):
            n = cost+length
            if b not in costs or n < costs[b]-1.e-9:
                costs[b],parent[b] = n,(a,key)
                heappush(queue,(n,b))
    return None


def clip_on_edge(points, start):
    """Project to one specific polyline span, leaving all other vertices alone."""
    picked = []
    for i,(a,b) in enumerate(zip(points,points[1:])):
        line = LineString([a,b])
        if line.length:
            foot = line.interpolate(line.project(Point(start)))
            picked.append((foot.distance(Point(start)), i, tuple(foot.coords[0])))
    return min(picked)


def report(scene):
    route, mixed, _, _ = trace(scene)
    start,goal = route.coords[0],route.coords[-1]
    features = [(f["properties"]["id"],f["properties"].get("kind"),
                 list(scene.polygon(f).coords))
                for f in scene.layers["ways"] if f.get("geometry")
                and f["geometry"]["type"] == "LineString"]
    eligible = [(k,t,p) for k,t,p in features if t in PEDESTRIAN_KINDS]
    strict = graph(eligible)
    source_incident = sorted((k,t) for k,t,p in features if start in p)
    strict_result = shortest(strict,start,goal)
    points, = [p for k,_,p in eligible if k == OVERLAY]
    offset,i,projected = clip_on_edge(points,start)
    if offset > MAX_DIAGNOSTIC_SNAP_M:
        raise ValueError("the documented 070 diagnostic projection drifted")
    soft = graph(eligible,(OVERLAY,i,projected))
    snap_result = shortest(soft,projected,goal)
    # Measure along the actual diagnostic candidate, not only the nominal
    # first edge. Same material precedence as the ground author rule: 5 m
    # service strips, flat caps. This says nothing about road-use permission.
    canvas = []
    for key,kind,coords in features:
        if kind == "service":
            line = LineString(coords)
            if route.dwithin(line, 5):
                canvas.append(line.buffer(SERVICE_WIDTH_M/2,cap_style="flat"))
    deck = unary_union(canvas)
    if snap_result:
        diag = LineString(snap_result["coordinates_en"])
        on_shared_m = round(diag.intersection(deck).length,6)
    else:
        on_shared_m = None
    override = LineString(points)
    near_end = Point(route.interpolate(sum(row[2] for row in mixed if row[1]=="service")))
    short = substring(override,override.project(Point(projected)),override.project(near_end))
    return dict(schema="world-three-pedestrian-join-qa/v1", start_en=start, goal_en=goal,
                eligible_kinds=sorted(PEDESTRIAN_KINDS), strict_nodes=len(strict),
                strict_start_is_vertex=start in strict, strict_finish_is_vertex=goal in strict,
                strict_exact_route=strict_result, exact_start_incident_ways=source_incident,
                diagnosis=dict(projected_onto=OVERLAY, projection_m=round(offset,9),
                    maximum_projection_m=MAX_DIAGNOSTIC_SNAP_M, not_a_map_edit=True,
                    route=snap_result, within_service_surface_m=on_shared_m,
                    eastward_070_m=round(short.length,6),
                    eastward_070_within_service_surface_m=round(short.intersection(deck).length,6)),
                mixed_fixture=dict(length_m=round(route.length,6),
                    service_length_m=round(sum(row[2] for row in mixed if row[1]=="service"),6),
                    way_ids=[r[0] for r in mixed],coordinates_en=list(route.coords)),
                scope="diagnostic route graph; no segregation, permission, field proof or controller run")


def run(pack, out):
    if digest(pack) != PACK_SHA256:
        raise ValueError("expected the pinned world pack")
    result = report(GateScene(pack))
    out.parent.mkdir(exist_ok=True,parents=True)
    save(out,result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("pack","out"):
        p.add_argument("--"+name,type=Path,required=True)
    run(**vars(p.parse_args()))

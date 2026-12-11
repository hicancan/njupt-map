"""Plan the continuous cross-campus playthrough and flag suspect seams before runtime."""
from __future__ import annotations

import argparse
from collections import defaultdict
from heapq import heappop, heappush
import json
import math
from pathlib import Path
import tarfile

from pyproj import Transformer
import zstandard

from src.world.audit import MEMBER, read_columns
from .postcards import digest, read

STOPS = (
    ("南门", "仙林/南门"), ("行政楼", "仙林/行政楼"), ("教1", "仙林/教1"),
    ("图书馆", "仙林/图书馆"), ("食堂", "仙林/一食堂"), ("宿舍", "仙林/梅苑"),
    ("鼎山", "仙林/greens/018"),
)
# This is the indoor-facing end of the known South Gate northbound walk,
# in authored local metres, not a second ground datum or a routing edge.
GATE_APPROACH_END = (49.5, -699.5)


def outdoor_walk(network):
    if network["format"] != "wayfind-graph/2":
        raise ValueError("expected the authored walking graph")
    nodes, edges = network["nodes"], network["edges"]
    flags = network["flags"]
    # The public flag marks outside connections, not accessibility of
    # mapped campus footways. Campus footways are usually walk|bike.
    required = flags["walk"]
    adjacency = defaultdict(list)
    for number, (u, v, length, kinds, *_) in enumerate(edges):
        if kinds & required != required or nodes[u][2] or nodes[v][2]:
            continue
        adjacency[u].append((v, length, number))
        adjacency[v].append((u, length, number))
    return adjacency


def nearest(adjacency, starts, goals):
    dist = {n: 0. for n in starts}
    path = {}
    queue = [(0., n) for n in sorted(starts)]
    while queue:
        d, u = heappop(queue)
        if d != dist[u]:
            continue
        if u in goals:
            route, target = [], u
            while u in path:
                v, edge = path[u]
                route.append((v, u, edge))
                u = v
            return d, u, target, list(reversed(route))
        for v, length, edge in adjacency[u]:
            new = length + d
            if new < dist.get(v, math.inf):
                dist[v] = new
                path[v] = u, edge
                heappush(queue, (new, v))
    raise ValueError("no mapped outdoor walk path between stops")


def finished_heights(path):
    with path.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as decoded:
        with tarfile.open(fileobj=decoded, mode="r|") as archive:
            for entry in archive:
                if entry.name != MEMBER + "finished.json":
                    continue
                src = json.load(archive.extractfile(entry))
                return {(x, z): y - .5 + src["nodes"][node][1] / src["units_per_m"]
                        for x, z, y, node in src["columns"]}
    return {}


def checkline(points, header, arrays, overrides):
    ground = []
    for x, z in points:
        i, j = math.floor(x) - header["x0"], math.floor(z) - header["z0"]
        if not 0 <= i < header["w"] or not 0 <= j < header["h"]:
            raise ValueError("mapped route exits the package footprint")
        g = overrides.get((math.floor(x), math.floor(z)), float(arrays["ground"][j, i]) + .5)
        wet = arrays["water"][j, i] != -32768
        bid = int(arrays["building"][j, i])
        solid = bool(bid and arrays["base"][j, i] - .5 < g + 1.7
                     and arrays["top"][j, i] - .5 > g)
        cell = (math.floor(x), math.floor(z))
        if not ground or ground[-1][0] != cell:
            ground.append((cell, g, bool(wet), solid))
    jumps = [{"from": a[0], "to": b[0], "step_m": round(b[1] - a[1], 3)}
             for a, b in zip(ground, ground[1:]) if abs(a[1] - b[1]) > .375]
    return {"cells": len(ground), "candidate_steps": jumps,
            "wet_cells": [x[0] for x in ground if x[2]],
            "body_intersections": [x[0] for x in ground if x[3]]}


def exterior_stop(network, adjacency, sid, node):
    """Use only the outdoor end of an existing mapped entrance connector."""
    return (node in adjacency and any(
        dest in network["targets"][sid] and length <= 8
        for dest, length, _ in adjacency[node]
    ))


def survey(network, pack, exterior_nodes=None):
    h, arrays = read_columns(pack, True)
    overrides = finished_heights(pack)
    easting, northing = h["origin_easting_northing"]
    to_local = Transformer.from_crs(4326, 32650, always_xy=True).transform

    def xy(point):
        x, z = to_local(*point[:2])
        return x-easting, z-northing

    adjacency = outdoor_walk(network)
    exterior_nodes = exterior_nodes or {}
    labels = dict(STOPS[1:])
    for label, node in exterior_nodes.items():
        if label not in labels or not exterior_stop(network, adjacency, labels[label], node):
            raise ValueError(f"{label}: exterior stop is not connected to a mapped entrance")
    legs = []
    candidate = min(adjacency, key=lambda node: (math.dist(GATE_APPROACH_END, xy(network["nodes"][node])), node))
    link = xy(network["nodes"][candidate])
    if math.dist(link, GATE_APPROACH_END) > 8:
        raise ValueError("review the connector from the tested gate approach to the authored walk graph")
    starts = {candidate}
    approach = [h["spawn"], GATE_APPROACH_END, link]
    stopped = None
    for ordinal, ((left, _), (right, sid)) in enumerate(zip(STOPS, STOPS[1:])):
        try:
            targets = {exterior_nodes[right]} if right in exterior_nodes else set(network["targets"][sid])
            distance, start, target, edges = nearest(adjacency, starts, targets)
            points = [approach[0] if not ordinal else xy(network["nodes"][start])]
            samples = [points[0]]
            traversed = []
            if ordinal == 0:
                traversed.append(approach[1:])
                distance += math.dist(*approach[:2]) + math.dist(*approach[1:])
            for u, v, index in edges:
                shape = network["shapes"][index]
                traversed.append(list(map(xy, shape if network["edges"][index][0] == u else reversed(shape))))
            for coords in traversed:
                for x, z in coords:
                    a, b = points[-1]
                    length = math.hypot(x-a, z-b)
                    if length < 1e-6:
                        continue
                    n = math.ceil(length / .25)
                    samples.extend((a+(x-a)*i/n, b+(z-b)*i/n) for i in range(1, n+1))
                    points.append((x, z))
            legs.append({"from": left, "to": right, "distance_m": round(distance, 3),
                         "start_node": start, "end_node": target,
                         "route_xz": points, **checkline(samples, h, arrays, overrides)})
            starts = {target}  # consecutive legs share one graph node, never jump anchors
        except (KeyError, ValueError) as error:
            stopped = {"from": left, "to": right, "reason": str(error)}
            break
    return {
        "kind": "route plan and static screening only; never counts as walking",
        "pack_sha256": digest(pack), "spawn_xz": h["spawn"], "legs": legs, "stopped": stopped,
        "south_gate_approach": approach,
        "exterior_stop_nodes": exterior_nodes,
        "runtime_pass": False, "possible_wet_cells_may_include_authored_bridges": True,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("pack", "network", "out"):
        p.add_argument("--" + flag, required=True, type=Path)
    p.add_argument("--exterior-stop", action="append", default=[], metavar="NAME=NODE",
                   help="use the existing outdoor end of a short target entrance edge")
    a = p.parse_args()
    overrides = {}
    try:
        for item in a.exterior_stop:
            label, node = item.split("=", 1)
            if label in overrides:
                raise ValueError("duplicate exterior stop")
            overrides[label] = int(node)
        report = survey(read(a.network), a.pack, overrides)
    except ValueError as error:
        p.error(str(error))
    report["network_sha256"] = digest(a.network)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for leg in report["legs"]:
        print(f"{leg['from']} → {leg['to']}: {leg['distance_m']:.1f} m,"
              f" suspicious seams {len(leg['candidate_steps'])}, wet cells {len(leg['wet_cells'])},"
              f" solid-envelope cells {len(leg['body_intersections'])}")
    if report["stopped"]:
        print(json.dumps(report["stopped"], ensure_ascii=False))


if __name__ == "__main__":
    main()

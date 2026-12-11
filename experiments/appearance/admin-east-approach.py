"""Read-only evidence for the administration building's eastern walk route."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import tarfile

from shapely.geometry import LineString, shape
import zstandard

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import load_layers, project_local  # noqa: E402
from src.world.audit import MEMBER, read_columns  # noqa: E402

ADMIN = "仙林/行政楼"


def read_finished(pack):
    with pack.open("rb") as src, zstandard.ZstdDecompressor().stream_reader(src) as decoded:
        with tarfile.open(fileobj=decoded, mode="r|") as archive:
            for member in archive:
                if member.name == MEMBER + "finished.json":
                    data = json.load(archive.extractfile(member))
                    return {(x, z): y - .5 + data["nodes"][node][1] / data["units_per_m"]
                            for x, z, y, node in data["columns"]}
    return {}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def report(pack, network, source):
    h, arrays = read_columns(pack, True)
    finish = read_finished(pack)
    graph = json.loads(network.read_text(encoding="utf-8"))
    if graph["format"] != "wayfind-graph/2":
        raise ValueError("expected a wayfind-graph/2")
    layers = load_layers(source, names=("ways", "buildings", "building_forms"))

    def local(geom):
        return project_local(geom, h["origin_easting_northing"])

    def features(layer):
        return {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers[layer]
                if f["geometry"]}

    def inspect(line):
        cells = []
        for i in range(math.ceil(line.length / .25) + 1):
            point = line.interpolate(i * .25)
            cell = math.floor(point.x), math.floor(point.y)
            if cells and cells[-1]["cell"] == cell:
                continue
            x, z = cell[0] - h["x0"], cell[1] - h["z0"]
            if not (0 <= x < h["w"] and 0 <= z < h["h"]):
                raise ValueError(f"sampled outside authored columns: {cell}")

            def field(name):
                return int(arrays[name][z, x])

            foot = finish.get(cell, field("ground") + .5)
            owner = field("building")
            cells.append({
                "cell": cell, "ground_m": foot, "wet": field("water") != -32768,
                "body": bool(owner and field("base") - .5 < foot + 1.7
                             and field("top") - .5 > foot),
                "owner": h["building_ids"][owner] if owner else None,
            })
        return {
            "cells": len(cells), "body_cells": [c for c in cells if c["body"]],
            "wet_cells": [c for c in cells if c["wet"]],
            "steps_m": [round(b["ground_m"] - a["ground_m"], 3) for a, b in zip(cells, cells[1:])
                        if abs(b["ground_m"] - a["ground_m"]) > .375],
        }

    ways = features("ways")
    footprint = features("buildings")[ADMIN]
    north_form = features("building_forms")[f"form/{ADMIN}/454"]
    measured = {}
    for name in ("1047", "3233", "4025", "2554"):
        sid = f"仙林/way/{name}"
        line = ways[sid]
        measured[sid] = {
            "length_m": round(line.length, 3),
            "inside_footprint_m": round(line.intersection(footprint).length, 3),
            "inside_north_form_m": round(line.intersection(north_form).length, 3),
            **inspect(line),
        }

    connectors = {}
    for name, entrance in graph["entrances"].items():
        if not name.startswith(f"{ADMIN}/"):
            continue
        connectors[name] = []
        for i, (a, b, length, flags, *_) in enumerate(graph["edges"]):
            if entrance not in (a, b) or not (graph["flags"]["walk"] & flags):
                continue
            if graph["nodes"][a][2] or graph["nodes"][b][2]:
                continue
            points = graph["shapes"][i] or [graph["nodes"][n][:2] for n in (a, b)]
            connectors[name].append({
                "edge": i, "nodes": [a, b], "length_m": length,
                **inspect(local(LineString(points))),
            })
    return {
        "kind": "source intersection and static column screening; not live play",
        "pack_sha256": sha256(pack),
        "network_sha256": sha256(network),
        "ways": measured,
        "connectors": connectors,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", required=True, type=Path)
    parser.add_argument("--network", required=True, type=Path)
    parser.add_argument("--source", default=ROOT, type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.pack, args.network, args.source), ensure_ascii=False, indent=2))

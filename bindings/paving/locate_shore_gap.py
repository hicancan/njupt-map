"""Place measured, unsupported XY intervals against the *authored*, not drawn, water.

Usage: python -m bindings.paving.locate_shore_gap MAP PACK SURVEY_JSON WATER_ID
       [--group drive-plaza] [--expected-dry LOCAL_WKB]

The optional WKB is the compiler's diagnostic dry domain before final packing;
it is not a substitute for the input shoreline. No surface or geometry is modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from shapely import from_wkb
from shapely.geometry import LineString, Point, shape

from src.map.authored import project_local, load_layers, origin_of


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def against(edges, area):
    line = LineString(edges)
    if len(line.coords) != 2 or line.length <= 0:
        raise ValueError("missing a positive two-endpoint gap")
    return {
        "length_mm": line.length * 1000,
        "covered_mm": line.intersection(area).length * 1000,
        "not_covered_mm": line.difference(area).length * 1000,
        "edge_to_boundary_mm": [area.boundary.distance(Point(p)) * 1000 for p in edges],
        "edge_covered": [bool(area.covers(Point(p))) for p in edges],
    }


def locate(root, pack, survey, water_id, group, expected_dry=None):
    probe = json.loads(survey.read_bytes())
    if probe["surface"] != "physical" or probe["pack_sha256"] != sha(pack / "twin.pack"):
        raise ValueError("the requested pack must match an actual physical-surface survey")
    manifest = json.loads((pack / "manifest.json").read_bytes())
    layers = load_layers(root)
    origin = origin_of(layers)
    if manifest["crs"] != "EPSG:32650" or list(manifest["origin_easting_northing"]) != origin:
        raise ValueError("the map origin and the probed pack must agree")
    feature, = [f for f in layers["waters"] if f["properties"]["id"] == water_id]
    water = project_local(shape(feature["geometry"]), origin)
    expected = from_wkb(expected_dry.read_bytes()) if expected_dry else None
    gaps = []
    for miss in probe["contacts"][group]["dry_voids_over_10um"]:
        edges = miss["edges_xy_m"]
        entry = {"edges_xy_m": edges, "raw_authored_wet": against(edges, water)}
        if expected is not None:
            entry["compiler_expected_dry"] = against(edges, expected)
        gaps.append(entry)
    return {
        "source_pack_sha256": probe["pack_sha256"],
        "station_file_sha256": probe["frozen_station_file_sha256"],
        "water_id": water_id,
        "waters_geojson_sha256": sha(root / "map/layers/waters.geojson"),
        "expected_dry_wkb_sha256": sha(expected_dry) if expected_dry else None,
        "group": group, "gaps": gaps,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("pack", type=Path)
    cli.add_argument("survey", type=Path)
    cli.add_argument("water_id")
    cli.add_argument("--group", default="drive-plaza")
    cli.add_argument("--expected-dry", type=Path)
    args = cli.parse_args()
    print(json.dumps(locate(**vars(args)), indent=2, ensure_ascii=False, allow_nan=False))

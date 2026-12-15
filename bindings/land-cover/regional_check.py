"""Measure the outer footprint and level ambiguities; forbid a topology-only green signoff.

Reads original author polygons and the small ODbL source extract for comparison.
The runtime partition is calculated *separately* on the compiler's physical
contours (which already have their pre-existing decimation tolerance).
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

from shapely import union_all
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from twinview_compile.regional_water import Body, from_layers, partition
from twinview_compile.terrain import Terrain


def fmt(x):
    return round(float(x), 5)


def make():
    layers = load_layers(ROOT)
    o = origin_of(layers)
    def local(g):
        return project_local(g, o)
    levels = Terrain.load(ROOT/"map/layers/terrain.geojson", local)
    authored = {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers["waters"]}
    source_file = ROOT/"observations/providers/osm/仙林/regional-cover-20261204.geojson"
    obs = json.loads(source_file.read_bytes())
    ways = {f["properties"]["way"]:local(shape(f["geometry"])) for f in obs["features"]}
    refs = {r["map_id"]:int(r["legacy_asset_id"].removeprefix("osm_way_"))
            for r in json.loads((ROOT/"bindings/ids.json").read_bytes())
            if r.get("legacy_asset_id", "").startswith("osm_way_") and r.get("map_id") in authored}

    mask = partition([Body(k, g, levels.water_m[k][1]) for k,g in authored.items()])
    physical = from_layers(layers["waters"],local,levels.water_m,
                           retaining_keys=json.loads((ROOT/"map/terrain-grade.json").read_bytes())["lake_relief"].keys())
    targets = []
    for pair in mask.overlaps:
        a,b = pair.keys
        s,t = refs[a],refs[b]
        intersection = ways[s].intersection(ways[t])
        targets.append({"ids":pair.keys,"source_ways":[s,t],
            "author_level_egm2008_m":[fmt(x+levels.origin_m) for x in pair.levels_m],
            "map_overlap_m2":fmt(pair.polygon.area),"current_source_overlap_m2":fmt(intersection.area),
            "action":"one horizontal plane" if len(set(pair.levels_m))==1 else "unknown wet; no dry support or water plane"})
    park = next(f for f in obs["features"] if f["properties"]["tags"].get("leisure")=="park")
    source_park = local(shape(park["geometry"]))
    authored_park = next(local(shape(f["geometry"])) for f in layers["greens"] if f["properties"].get("name")=="羊山公园")
    hill = next(local(shape(f["geometry"])) for f in layers["greens"] if f["properties"].get("name")=="鼎山")
    return {"registered_levels":len(levels.water_m),"datum":levels.origin_m,
        "original_wet_area_m2":fmt(mask.wet.area),"original_uncertain_m2":fmt(mask.uncertain.area),
        "physical_wet_area_m2":fmt(physical.wet.area),"physical_uncertain_m2":fmt(physical.uncertain.area),
        "partition_unaccounted_wet_m2":fmt(mask.wet.difference(mask.uncertain.union(union_all(list(mask.by_level.values())))).area),
        "overlap_sources":targets,"yangshan_park":{
            "scope":"membership comparison only: land use park does not classify grass, woodland or slope.",
            "way":park["properties"]["way"],"source_area_m2":fmt(source_park.area),"source_bounds_m":list(map(fmt,source_park.bounds)),
            "authored_bounds_m":list(map(fmt,authored_park.bounds)),
            "outside_authored_area_m2":fmt(source_park.difference(authored_park).area),
            "inside_source_iou":fmt(source_park.intersection(authored_park).area/source_park.union(authored_park).area)},
        "ding_hill_authored_bounds_m":list(map(fmt,hill.bounds))}
if __name__=="__main__":
    print(json.dumps(make(),ensure_ascii=False,indent=2,allow_nan=False))

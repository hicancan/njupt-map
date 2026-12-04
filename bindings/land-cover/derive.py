"""Compare authored polygons with the licensed, archived OSM observations.

This is a maintainer check, NOT a build input. Import only a physical cover
label, never the reference geometry or the provider ID into the authored map.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from pyproj import Transformer
from shapely import STRtree, union_all
from shapely.geometry import LineString, Polygon, shape
from shapely.ops import polygonize_full, transform

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ("observations/providers/osm/仙林/raw.json", "observations/spatial/osm_map_20260930.json")
PROJECT = Transformer.from_crs("EPSG:4326", "EPSG:32650", always_xy=True).transform
REGIONAL_SOURCE = "observations/providers/osm/仙林/regional-cover-20261204.geojson"
MIN_IOU = .99
MAX_BOUNDARY_M = .15
GREEN = {("landuse", "grass"): "grass", ("landuse", "meadow"): "meadow",
         ("landuse", "forest"): "woodland", ("natural", "wood"): "woodland",
         ("natural", "scrub"): "scrub"}
WATER = {"pond", "lake", "basin"}


def classification(tags):
    green = {cover for (key, value), cover in GREEN.items() if tags.get(key) == value}
    if len(green) == 1 and tags.get("natural") != "water":
        return "greens", green.pop()
    if tags.get("natural") == "water":
        return "waters", tags.get("water") if tags.get("water") in WATER else "water"
    # A park/recreation ground gives land use, not physical vegetation.
    return None


def embedded_line(rec):
    coords = rec.get("geometry", [])
    if len(coords) < 2 or not all(isinstance(p, dict) and {"lon", "lat"} <= p.keys() for p in coords):
        return None
    return LineString([(p["lon"], p["lat"]) for p in coords])


def relation_geometry(relation, lines):
    groups = {"outer": [], "inner": []}
    for m in relation["members"]:
        if m["type"] != "way" or m["role"] not in groups:
            return
        line = lines.get(m["ref"])
        if line is None:
            line = embedded_line(m)
        if line is None:
            return
        groups[m["role"]].append(line)

    def rings(parts):
        geoms, cuts, dangles, invalid = polygonize_full(parts)
        if any(not p.is_empty for p in (cuts, dangles, invalid)):
            return None
        return union_all(list(geoms.geoms))

    exterior, holes = rings(groups["outer"]), rings(groups["inner"])
    if exterior is None or holes is None or (not holes.is_empty and not exterior.covers(holes)):
        return
    return exterior.difference(holes)


def source_features(root):
    refs = {"greens": [], "waters": []}
    digests = {}
    for filename in SOURCES:
        data = (root / filename).read_bytes()
        digests[filename] = hashlib.sha256(data).hexdigest()
        records = json.loads(data)["elements"]
        nodes = {n["id"]: (n["lon"], n["lat"]) for n in records if n["type"] == "node"}
        lines = {}
        for w in records:
            if w["type"] != "way" or len(w.get("nodes", ())) < 2:
                continue
            if all(v in nodes for v in w["nodes"]):
                lines[w["id"]] = LineString(nodes[v] for v in w["nodes"])
            elif len(w.get("geometry", ())) == len(w["nodes"]):
                line = embedded_line(w)
                if line is not None:
                    lines[w["id"]] = line
        for f in records:
            tags = f.get("tags", {})
            selected = classification(tags)
            if not selected:
                continue
            if f["type"] == "way" and f["id"] in lines and lines[f["id"]].is_ring:
                geo = Polygon(lines[f["id"]])
            elif f["type"] == "relation" and tags.get("type") == "multipolygon":
                geo = relation_geometry(f, lines)
            else:
                continue
            if geo is None or geo.is_empty or not geo.is_valid:
                continue
            for piece in getattr(geo, "geoms", (geo,)):
                if piece.geom_type == "Polygon" and piece.area > 0:
                    ref = {"source": filename, "osm": f'{f["type"]}/{f["id"]}',
                           "version": f["version"], "cover": selected[1]}
                    refs[selected[0]].append((ref, transform(PROJECT, piece)))
    # A few complete ways were retrieved to check a regional water conflict;
    # they are slimmed to geometry + geographical tags and source receipts.
    # The strict same-polygon test, including edge displacement, still applies.
    regional = (root / REGIONAL_SOURCE).read_bytes()
    digests[REGIONAL_SOURCE] = hashlib.sha256(regional).hexdigest()
    for f in json.loads(regional)["features"]:
        props = f["properties"]
        selected = classification(props["tags"])
        if selected:
            ref = {"source": REGIONAL_SOURCE, "osm": f'way/{props["way"]}',
                   "version": props["version"], "cover": selected[1]}
            refs[selected[0]].append((ref, transform(PROJECT, shape(f["geometry"]))))
    return refs, digests


def bind(p, refs, index):
    matches = []
    for i in index.query(p, predicate="intersects"):
        ref, q = refs[i]
        iou = p.intersection(q).area / p.union(q).area
        if iou < MIN_IOU:
            continue
        displacement = p.boundary.hausdorff_distance(q.boundary)
        if displacement > MAX_BOUNDARY_M:
            continue
        matches.append((iou, displacement, ref))
    if not matches or len({r["cover"] for _, _, r in matches}) != 1:
        return None
    best = min(matches, key=lambda m: (-m[0], m[1], -m[2]["version"], m[2]["osm"], m[2]["source"]))
    return {**best[2], "iou": round(best[0], 9), "boundary_hausdorff_m": round(best[1], 6)}


def derive(root):
    refs, digests = source_features(root)
    layers, evidence = {}, {}
    for layer in ("greens", "waters"):
        fc = json.loads((root / f"map/layers/{layer}.geojson").read_bytes())
        tree = STRtree([q for _, q in refs[layer]])
        evidence[layer] = []
        for f in fc["features"]:
            p = f["properties"]
            ref = bind(transform(PROJECT, shape(f["geometry"])), refs[layer], tree)
            p.pop("cover", None)
            if ref:
                p["cover"] = ref["cover"]
                evidence[layer].append({"map_id": p["id"], **ref})
        layers[layer] = fc
    return layers, {"crs": "EPSG:32650", "min_iou": MIN_IOU, "max_boundary_m": MAX_BOUNDARY_M,
                    "attribution": "© OpenStreetMap contributors, ODbL 1.0", "sources": digests,
                    "matches": evidence}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true", help="refresh author classifications and evidence")
    p.add_argument("--root", type=Path, default=ROOT)
    args = p.parse_args()
    layers, evidence = derive(args.root)
    for layer, fc in layers.items():
        path = args.root / f"map/layers/{layer}.geojson"
        if args.write:
            path.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
        elif json.loads(path.read_bytes()) != fc:
            raise SystemExit(f"stale physical cover on {layer}")
    path = args.root / "bindings/land-cover/osm-matches.json"
    if args.write:
        path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif json.loads(path.read_bytes()) != evidence:
        raise SystemExit("stale comparison")
    for layer, records in evidence["matches"].items():
        print(layer, len(records), dict(Counter(r["cover"] for r in records)))


if __name__ == "__main__":
    main()

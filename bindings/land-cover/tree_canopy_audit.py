"""Reconcile deployed canopy anchors against an exact compiled baseline.

Run "capture" on the release compiler (it also writes the baseline pack).
Run "reconcile" once with the historic compiler and then "verify" against
a new pack. No mode fetches data or modifies input files.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from pyproj import Transformer
from shapely import STRtree, from_wkb, to_wkb
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union

from restore_east_avenue import PACK_SHA, capture as capture_legacy

ROOT = Path(__file__).resolve().parents[2]
MATCH_M = .002
FIELDS = ("green_id", "ground_cover", "live_chunk", "longitude", "latitude",
          "legacy_planting_rule", "excluded_by", "decision", "tree_id",
          "road_fabric_m", "physical_paving_m", "entry_transition_m")


def load(path):
    return json.loads(path.read_bytes())


def compiler_masks(map_root, mask_file, out):
    import twinview_compile.compiler as compiler
    from twinview_compile.planting import planting_zones

    sys.path.insert(0, str(map_root))
    from src.map.authored import project_local, load_layers, origin_of
    from src.twin.__main__ import main as build

    layers = load_layers(map_root)
    origin = origin_of(layers)
    landscape = map_root / "twin/landscape"
    rules, spec = (load(landscape / name) for name in ("ground.json", "planting.json"))

    def local(geometry):
        return project_local(geometry, origin)

    campus = unary_union([local(shape(f["geometry"])) for f in layers["campuses"]])
    allowed, _ = planting_zones(layers, local, rules, spec, campus)
    masks = {"planting_clearance": allowed}
    plan_roads, build_paving, cut_skin, tiles = (
        compiler.plan_roads, compiler.build_paving, compiler.entry_transitions.cut_skin, compiler.tiles
    )
    refs = {}

    def roads(*args, **kwargs):
        refs["roads"] = plan_roads(*args, **kwargs)
        return refs["roads"]

    def paving(*args, **kwargs):
        refs["paving"] = build_paving(*args, **kwargs)
        return refs["paving"]

    def entries(pieces, authored):
        masks.update({f"entry:{key}": item.ground_cut() for key, item in authored.items()})
        return cut_skin(pieces, authored)

    def save(*args, **kwargs):
        masks.update(road_fabric=refs["roads"].footprint, physical_paving=refs["paving"].footprint)
        mask_file.write_text(json.dumps({name: to_wkb(geom, hex=True) for name, geom in masks.items()}),
                             encoding="utf-8")
        return tiles(*args, **kwargs)

    old_argv = sys.argv
    try:
        compiler.plan_roads, compiler.build_paving = roads, paving
        compiler.entry_transitions.cut_skin, compiler.tiles = entries, save
        sys.argv = [old_argv[0], "--out", str(out)]
        build()
    finally:
        sys.argv = old_argv
        compiler.plan_roads, compiler.build_paving = plan_roads, build_paving
        compiler.entry_transitions.cut_skin, compiler.tiles = cut_skin, tiles


def unpack(folder):
    from twinview_compile.pack import load_pack, read_packed_section

    manifest, raw = load_pack(folder)
    palette = read_packed_section(raw, manifest["palette"])[0]
    leaf = {idx for idx, mat in enumerate(manifest["materials"]) if mat["pattern"]["kind"] == "foliage"}
    anchors = {}
    for chunk in [manifest["eager"], *manifest["chunks"]]:
        local, _, _, instances = read_packed_section(raw, chunk)
        for instance in instances:
            mesh = instance[7]
            slot = palette[mesh] if mesh < len(palette) else local[mesh - len(palette)]
            if slot[5] not in leaf:
                continue
            point = instance[:2]
            if point in anchors:
                raise ValueError(f"repeated foliage anchor: {point}")
            anchors[point] = (chunk.get("id", "eager"), mesh < len(palette))
    return manifest, raw, anchors


def unmatched(before, after):
    candidates = STRtree([Point(v) for v in after])
    return [v for v in before if len(candidates.query(Point(v), predicate="dwithin", distance=MATCH_M)) == 0]


def projectors(origin):
    to_utm = Transformer.from_crs(4326, 32650, always_xy=True)
    to_wgs = Transformer.from_crs(32650, 4326, always_xy=True)

    def local(lon, lat, z=None):
        x, y = to_utm.transform(lon, lat)
        return x - origin[0], y - origin[1]

    def wgs(x, y):
        return tuple(round(v, 10) for v in to_wgs.transform(x + origin[0], y + origin[1]))

    return local, wgs


def reconcile(args):
    old_m, old_raw, old = unpack(args.live)
    new_m, _, new = unpack(args.baseline)
    if sha256(old_raw).hexdigest() != PACK_SHA or old_m["origin_easting_northing"] != new_m["origin_easting_northing"]:
        raise ValueError("expected the pinned deployed pack and a matching local origin")
    local, wgs = projectors(old_m["origin_easting_northing"])
    legacy = {struct.unpack("<ff", struct.pack("<ff", point.x, point.y)): (point, attrs)
              for point, attrs in capture_legacy(args.legacy_map)}
    masks = {name: from_wkb(bytes.fromhex(raw)) for name, raw in load(args.masks).items()}
    allowed = masks.pop("planting_clearance")
    entry = unary_union([geom for name, geom in masks.items() if name.startswith("entry:")])
    greens = [(transform(local, shape(f["geometry"])), f["properties"])
              for f in load(args.map / "map/layers/greens.geojson")["features"]]
    layer = load(args.map / "twin/landscape/trees.geojson")
    accept = set(load(args.map / "twin/landscape/planting.json")["greens"]["tree_covers"])
    rows = []
    reasons = Counter()
    for i, xy in enumerate(sorted(unmatched(old, new)), 1):
        point, attrs = legacy[xy]
        parcels = [f for g, f in greens if g.covers(point)]
        if len(parcels) != 1:
            raise ValueError(f"missing or ambiguous greens at {xy}")
        cover = parcels[0].get("cover", "unknown")
        if attrs["rule"] != "green" or cover in accept:
            raise ValueError(f"not explained by the cover gate: {xy}")
        clashes = [name for name, mask in masks.items() if mask.covers(point)]
        decision = "held:" + ";".join(clashes or ["planting_clearance"]) if clashes or not allowed.covers(point) else "restored"
        lon, lat = wgs(point.x, point.y)
        ident = ""
        if decision == "restored":
            ident = f"仙林/树位/{i:03}"
            props = dict(id=ident, **{k: attrs[k] for k in ("species", "height_m", "crown_m", "seed")})
            layer["features"].append({"type": "Feature", "properties": props,
                                     "geometry": {"type": "Point", "coordinates": [lon, lat]}})
        rows.append((parcels[0]["id"], cover, old[xy][0], f"{lon:.10f}", f"{lat:.10f}",
                     attrs["rule"], "woodland_only", decision, ident,
                     f'{masks["road_fabric"].distance(point):.3f}',
                     f'{masks["physical_paving"].distance(point):.3f}', f"{entry.distance(point):.3f}"))
        reasons[decision] += 1
    with args.csv.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows(sorted(rows, key=lambda r: (r[0], r[2], r[8])))
    body = ",\n".join(json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in layer["features"])
    args.trees.write_text('{"type":"FeatureCollection","features":[\n' + body + '\n]}\n', encoding="utf-8")
    print(json.dumps(dict(live=len(old), baseline=len(new), added=len(unmatched(new, old)), decisions=reasons)))


def verify(args):
    om, _, old = unpack(args.live)
    bm, base_blob, before = unpack(args.baseline)
    fm, fixed_blob, after = unpack(args.fixed)
    if om["origin_easting_northing"] != bm["origin_easting_northing"] or bm["origin_easting_northing"] != fm["origin_easting_northing"]:
        raise ValueError("different scene origin")

    def eager(manifest, payload):
        data = manifest["eager"]
        return payload[data["offset"]:data["offset"] + data["length"]]

    local, _ = projectors(fm["origin_easting_northing"])
    rows = [f for f in load(args.trees)["features"] if f["properties"]["id"].startswith("仙林/树位/")]
    keys = list(after)
    spatial = STRtree([Point(xy) for xy in keys])
    for row in rows:
        p = Point(local(*row["geometry"]["coordinates"]))
        hits = spatial.query(p, predicate="dwithin", distance=MATCH_M)
        if len(hits) != 1 or not after[keys[hits[0]]][1]:
            raise ValueError(f"expected exactly one shared foliage instance at {p}")
    receipt = dict(
        live=len(old), baseline=len(before), fixed=len(after), restored=len(rows),
        lost_baseline=len(unmatched(before, after)), remaining_live=len(unmatched(old, after)),
        new_relative_to_live=len(unmatched(after, old)), unchanged_eager=eager(bm, base_blob) == eager(fm, fixed_blob),
        baseline_pack_bytes=len(base_blob), restored_pack_bytes=len(fixed_blob),
        baseline_manifest_bytes=(args.baseline / "manifest.json").stat().st_size,
        restored_manifest_bytes=(args.fixed / "manifest.json").stat().st_size,
        baseline_pack_sha256=sha256(base_blob).hexdigest(), fixed_pack_sha256=sha256(fixed_blob).hexdigest(),
    )
    print(json.dumps(receipt, indent=2))
    if receipt["lost_baseline"] or receipt["remaining_live"] or receipt["new_relative_to_live"] or not receipt["unchanged_eager"]:
        raise SystemExit("canopy reconciliation failed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    for mode, options in [
        ("capture", ("map", "masks", "out")),
        ("reconcile", ("map", "legacy-map", "live", "baseline", "masks", "csv", "trees")),
        ("verify", ("live", "baseline", "fixed", "trees")),
    ]:
        parser = modes.add_parser(mode)
        for option in options:
            parser.add_argument(f"--{option}", type=lambda x: Path(x).resolve(), required=True)
    args = cli.parse_args()
    if args.mode == "capture":
        compiler_masks(args.map, args.masks, args.out)
    elif args.mode == "reconcile":
        reconcile(args)
    else:
        verify(args)

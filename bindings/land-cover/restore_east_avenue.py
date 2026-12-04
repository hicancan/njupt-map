"""Recover the released east-avenue canopy anchors without reusing its ground-cover filter."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform

SITE = "仙林/greens/016"
PACK_SHA = "e62465c133c6b8923969c578924af8682354a71124f970f549cdaecafbedf3bf"


class ModelCaptured(Exception):
    pass


def capture(legacy_map: Path):
    import twinview_compile.compiler as compiler

    sys.path.insert(0, str(legacy_map))
    from src.twin.__main__ import main as build

    original = compiler.plant
    rows = []

    def record(*args, **kwargs):
        rows.extend(original(*args, **kwargs))
        raise ModelCaptured

    with TemporaryDirectory() as scratch:
        old_argv = sys.argv
        try:
            compiler.plant = record
            sys.argv = [old_argv[0], "--out", scratch]
            build()
        except ModelCaptured:
            pass
        finally:
            sys.argv = old_argv
            compiler.plant = original
    return rows


def released_anchors(path: Path):
    from twinview_compile.pack import load_pack, read_packed_section

    manifest, payload = load_pack(path)
    if hashlib.sha256(payload).hexdigest() != PACK_SHA:
        raise ValueError("expected the deployed map-v1.0.0 pack")
    palette = read_packed_section(payload, manifest["palette"])[0]
    leaves = {i for i, mat in enumerate(manifest["materials"])
              if mat["pattern"]["kind"] == "foliage"}
    points = set()
    for chunk in manifest["chunks"]:
        local, _, _, instances = read_packed_section(payload, chunk)
        material = [entry[5] for entry in palette + local]
        points.update((entry[0], entry[1]) for entry in instances if material[entry[7]] in leaves)
    return manifest["origin_easting_northing"], points


def generate(legacy_map: Path, deployed: Path) -> str:
    (ox, oy), anchors = released_anchors(deployed)
    to_xy = Transformer.from_crs(4326, 32650, always_xy=True)
    to_wgs = Transformer.from_crs(32650, 4326, always_xy=True)

    def local(x, y, z=None):
        a, b = to_xy.transform(x, y)
        return a - ox, b - oy

    layer = json.loads((legacy_map / "map/layers/greens.geojson").read_bytes())
    polygon = next(shape(f["geometry"]) for f in layer["features"] if f["properties"]["id"] == SITE)
    domain = transform(local, polygon)
    recovered = []
    for point, attrs in capture(legacy_map):
        if attrs["rule"] != "green" or not domain.covers(Point(point.x, point.y)):
            continue
        if struct.unpack("<ff", struct.pack("<ff", point.x, point.y)) not in anchors:
            raise ValueError(f"legacy authoring anchor {point} not in the released foliage")
        recovered.append((point.x, point.y, attrs))
    if len(recovered) != 252:
        raise ValueError("unexpected released avenue anchor count")

    rows = []
    for i, (x, y, attrs) in enumerate(sorted(recovered), 1):
        lon, lat = to_wgs.transform(x + ox, y + oy)
        props = {"id": f"仙林/教学区东侧/树位/{i:03}"}
        props.update({k: attrs[k] for k in ("species", "height_m", "crown_m", "seed")})
        rows.append({"type": "Feature", "properties": props,
                     "geometry": {"type": "Point", "coordinates": [round(lon, 10), round(lat, 10)]}})
    body = ",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows)
    return '{"type":"FeatureCollection","features":[\n' + body + '\n]}\n'


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--legacy-map", type=Path, required=True)
    p.add_argument("--deployed", type=Path, required=True)
    args = p.parse_args()
    print(generate(args.legacy_map.resolve(), args.deployed.resolve()), end="")

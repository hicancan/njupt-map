"""Export authored checkpoint specs with the exact match-2 camera lens and datum."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile

import numpy as np
from shapely.geometry import shape
import zstandard

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from src.map.authored import load_layers, origin_of, project_local
from src.map.shopfronts import shopfronts
from src.world.format import ARRAYS, FORMAT, VERSION

LOCK = json.loads((HERE / "sources.json").read_bytes())
LANDSCAPE = ROOT / "twin/landscape"
LAYER_NAMES = ("campuses", "buildings", "building_forms", "entrances", "surfaces",
               "ways", "waters", "greens", "sports", "terrain", "places")
SITES = {"bookshop": "W1", "library-sw": "P4"}


def verify_inputs():
    # Permit the pilot branch to advance; only its actual upstream inputs are frozen.
    inputs = [f"map/layers/{name}.geojson" for name in LAYER_NAMES] + [
        "map/terrain-grade.json", "twin/landscape", "twin/buildings", "src/world/vegetation.py",
        "twin/vocabulary/materials.json", "src/map/authored.py", "src/map/storey_levels.py",
        "src/map/shopfronts.py", "src/world/format.py", "uv.lock",
    ]
    subprocess.run(["git", "diff", "--exit-code", "--no-ext-diff", "--name-only",
                    LOCK["map_commit"], "--", *inputs], cwd=ROOT, check=True)


def packed_terrain(path):
    """Only consume the grade and host lookup, never the voxel building mesh."""
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != LOCK["world_pack_sha256"]:
            raise ValueError("expected unmodified 1.0.26 world.pack")
        src.seek(0)
        data = {}
        with zstandard.ZstdDecompressor().stream_reader(src) as stream:
            with tarfile.open(fileobj=stream, mode="r|") as tar:
                for entry in tar:
                    folder = "luanti/games/njupt/mods/campus/"
                    if entry.name in [folder + f for f in ("campus.json", "campus.bin", "vegetation.json")]:
                        data[Path(entry.name).name] = tar.extractfile(entry).read()
    h = json.loads(data["campus.json"])
    if (h["format"], h["version"], h["crs"], h["arrays"]) != (
            FORMAT, VERSION, "EPSG:32650", [f"{name}:{kind}" for name, kind, _ in ARRAYS]):
        raise ValueError("unexpected published grid")
    raw = zstandard.ZstdDecompressor().decompress(data["campus.bin"])
    count, offset = h["h"] * h["w"], 0
    planes = {}
    for name, _, dtype in ARRAYS:
        a = np.frombuffer(raw, dtype, count=count, offset=offset)
        planes[name] = a.reshape(h["h"], h["w"])
        offset += a.nbytes
    if offset != len(raw):
        raise ValueError("packed grid length mismatch")
    return h, planes, json.loads(data["vegetation.json"])


def xyz(e, n, u):
    return [round(float(c), 6) for c in (e, n, u)]


def entry_lips_enu(entry, seat):
    """Upper nosing endpoints on the exact support profile, ordered uphill."""
    return [[xyz(x, y, top) for x, y in edge.coords]
            for edge, _, top in entry.support_profile(seat)["edges"]]


def rings(poly, ground):
    if poly.geom_type != "Polygon" or poly.is_empty or not poly.is_valid:
        raise ValueError("expected one valid authored polygon")
    return [[xyz(e, n, ground) for e, n in list(r.coords)[:-1]]
            for r in [poly.exterior, *poly.interiors]]


def camera(source, ground):
    lens = source["pose"]
    x, y, z = lens["position"]
    yaw, pitch = (math.radians(lens[k]) for k in ("yaw_deg", "pitch_deg"))
    # The volume's recorded eye and quantized client yaw supersede the original feet trace.
    if (source["feet"] != [x, ground, z] or abs(y - ground - 1.47) > 1e-6
            or abs(math.remainder(yaw - source["trace_yaw_rad"], math.tau)) > math.radians(.023)):
        raise ValueError("camera does not agree with source position/angle")
    pos = [x + .5, y, -z - .5]
    direction = [-math.sin(yaw) * math.cos(pitch), -math.sin(pitch),
                 -math.cos(yaw) * math.cos(pitch)]
    return dict(id=source["id"], position=pos,
                target=[round(p + d, 12) for p, d in zip(pos, direction, strict=True)],
                vfov=lens["fov_deg"], viewport=lens["viewport"], crop=source["crop"],
                near=.1, far=lens["view_distance_m"], fog_start=lens["fog_start"],
                device_pixel_ratio=lens["device_pixel_ratio"])


class Scene:
    def __init__(self, pack):
        self.header, self.planes, self.vegetation = packed_terrain(pack)
        self.layers = load_layers(ROOT, names=LAYER_NAMES)
        self.origin = origin_of(self.layers)
        datum, = [f["properties"]["height_m"] for f in self.layers["terrain"]
                  if f["properties"]["kind"] == "datum"]
        if (self.origin != self.header["origin_easting_northing"]
                or datum != self.header["datum_height_m"]):
            raise ValueError("world and authored coordinate frames diverge")
        self.materials = json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes())
        proxy_materials = json.loads((ROOT / "world-three/authors/proxy-materials.json").read_bytes())
        if self.materials.keys() & proxy_materials.keys():
            raise ValueError("duplicate proxy material in map vocabulary")
        self.materials.update(proxy_materials)
        self.corner = json.loads((LANDSCAPE / "corner-shades/library-southwest.json").read_bytes())
        self.row, = json.loads((LANDSCAPE / "shopfronts.json").read_bytes())["rows"]
        self.shop, = shopfronts(ROOT, self.layers, self.local, self.materials)
        self.backdrop = self.lookup("building_forms", self.row["backdrop"])["properties"]["building"]
        self.hosts = {"bookshop": self.backdrop, "library-sw": self.corner["building"]}
        from entries import resolve_entries
        self.entries = resolve_entries(self)

    def local(self, geom):
        return project_local(geom, self.origin)

    def polygon(self, f):
        return self.local(shape(f["geometry"]))

    def lookup(self, layer, key):
        f, = [f for f in self.layers[layer] if f["properties"]["id"] == key]
        return f

    def grade(self, east, north):
        j = math.floor(north) - self.header["z0"]
        i = math.floor(east) - self.header["x0"]
        if not (0 <= j < self.header["h"] and 0 <= i < self.header["w"]):
            raise ValueError("outside datum grid")
        return int(self.planes["ground"][j, i]) + .5

    def seat(self, ident):
        owner = self.header["building_ids"].index(ident)
        levels, counts = np.unique(self.planes["ground"][self.planes["building"] == owner],
                                   return_counts=True)
        return int(levels[counts.argmax()]) + .5

    def spec(self, site):
        ident = self.hosts[site]
        host = self.lookup("buildings", ident)
        seat = self.seat(ident)
        floor = seat
        outline = self.polygon(host)
        footprint = outline
        height = host["properties"]["height_m"]
        details = {}
        if site == "bookshop":
            footprint = self.shop.plan
            mean = np.concatenate(list(self.shop.surfaces.values())).mean(axis=0)
            floor = self.grade(*mean[:2])
            height = max(high for _, _, high in self.shop.volumes)
            details["shopfront"] = self.row
        else:
            details["corner"] = self.corner
        details["building"] = host["properties"]
        forms = {}
        for row in self.layers["building_forms"]:
            props = row["properties"]
            if props["building"] == ident:
                poly = self.polygon(row) if row["geometry"] else outline
                forms[props["id"]] = dict(footprint_enu=rings(poly, seat), ground_m=seat,
                                          base_m=props["base"] or 0, top_m=props["top"])
        for entry in self.entries:
            if entry.owner == ident:
                # Pass the actual upper nosing endpoints to Blender before
                # dropping the obsolete massing forms. No second width survey.
                details.setdefault("entry_lips_enu", {})[entry.id] = entry_lips_enu(entry, seat)
                for key in entry.replace_forms:
                    del forms[key]
        entrances = {}
        for row in self.layers["entrances"]:
            props = row["properties"]
            if props["parent"] == ident:
                pt = self.polygon(row)
                entrances[props["id"]] = xyz(pt.x, pt.y, seat)
        source, = [c for c in LOCK["cameras"] if c["id"] == SITES[site]]
        x, _, z = source["feet"]
        lens = camera(source, self.grade(x + .5, z + .5))
        center = footprint.centroid
        return dict(schema="world-three-checkpoint/v1", site_id=site, map_commit=LOCK["map_commit"],
                    origin_easting_northing=self.origin, datum_height_m=self.header["datum_height_m"],
                    anchor_enu=xyz(center.x, center.y, floor), ground_m=floor, height_m=round(height, 6),
                    footprint_enu=rings(footprint, floor), host_footprint_enu=rings(outline, seat),
                    forms=forms, entrances=entrances, cameras=[lens], **details)


def save(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
                                 sort_keys=True) + "\n").encode())
    print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", required=True, type=Path)
    p.add_argument("--out", default=ROOT / "build/world-three/truth", type=Path)
    p.add_argument("--specs-only", action="store_true", help="skip the surrounding mesh")
    args = p.parse_args()
    verify_inputs()
    scene = Scene(args.pack)
    args.out.mkdir(parents=True, exist_ok=True)
    specs = [scene.spec(site) for site in SITES]
    for spec in specs:
        save(args.out / (spec["site_id"] + ".json"), spec)
    if not args.specs_only:
        from context import compile_context
        save(args.out / "context.json", compile_context(scene, specs))


if __name__ == "__main__":
    main()

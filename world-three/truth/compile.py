"""Export authored checkpoint specs with the exact match-2 camera lens and datum."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import tarfile

import numpy as np
from shapely.geometry import shape
import zstandard

HERE = Path(__file__).resolve().parent
from scene_inputs import root

CODE_ROOT = HERE.parents[1]
ROOT = root()

from src.map.authored import load_layers, origin_of, project_local
from src.map.shopfronts import shopfronts
from src.world.format import ARRAYS, FORMAT, VERSION

LOCK = json.loads((HERE / "sources.json").read_bytes())
LANDSCAPE = ROOT / "twin/landscape"
LAYER_NAMES = ("campuses", "buildings", "building_forms", "entrances", "surfaces",
               "ways", "waters", "greens", "sports", "terrain", "places")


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
        proxy_materials = json.loads((CODE_ROOT / "world-three/authors/proxy-materials.json").read_bytes())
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

def save(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
                                 sort_keys=True) + "\n").encode())
    print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())

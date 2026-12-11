"""Shared authored stripe geometry and its canonical vocabulary material."""

import json

import numpy as np
from PIL import ImageColor
from shapely.geometry import LineString

ROAD_PAINT_MATERIAL = "road-marking-white"


def paint_rgb(root):
    materials = json.loads((root / "twin/vocabulary/materials.json").read_bytes())
    return ImageColor.getrgb(materials[ROAD_PAINT_MATERIAL]["base_color"])


def observed_crossings(spec, anchors):
    """Original paint geometry; metre offsets are east/north from an authored place.

    The first and last stations delimit stripe *centres*. An optional normalized
    station series preserves observed phase without baking in a list of meshes.
    Each consumer clips the same planar geometry to its actual road surface.
    """
    for entry in spec["crossings"]:
        centre = anchors[entry["anchor"]]
        start, end = (np.array([centre.x, centre.y]) + offset for offset in entry["ends_m"])
        axis = end - start
        stations = np.asarray(entry["fraction"], dtype=float)
        width, depth = entry["span_m"], entry["paint_m"]
        if (len(stations) < 2 or stations[0] != 0 or stations[-1] != 1
                or not np.isfinite(stations).all() or not (np.diff(stations) > 0).all()
                or not (0 < depth < width) or not np.linalg.norm(axis) > 0):
            raise ValueError("invalid observed crossing dimensions or stations")
        side = np.array([-axis[1], axis[0]]) / np.linalg.norm(axis) * width / 2
        for t in stations:
            point = start + t * axis
            yield LineString([point - side, point + side]).buffer(depth / 2, cap_style="flat")

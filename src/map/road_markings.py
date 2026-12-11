"""Canonical vocabulary binding for the existing authored road paint."""

import json

from PIL import ImageColor

ROAD_PAINT_MATERIAL = "road-marking-white"


def paint_rgb(root):
    materials = json.loads((root / "twin/vocabulary/materials.json").read_bytes())
    return ImageColor.getrgb(materials[ROAD_PAINT_MATERIAL]["base_color"])

"""An offline visual check of the authored layers; not a client map format."""
from pathlib import Path

from PIL import Image, ImageDraw
from shapely.geometry import shape
from shapely.ops import unary_union


def render_preview(path: Path, layers: dict[str, list[dict]], width: int = 1600, height: int = 1200):
    geoms = [shape(f["geometry"]) for fs in layers.values() for f in fs if f.get("geometry")]
    minx, miny, maxx, maxy = unary_union(geoms).bounds
    pad = 0.0005
    minx -= pad
    miny -= pad
    maxx += pad
    maxy += pad

    def px(c):
        return ((c[0] - minx) / (maxx - minx) * width, height - (c[1] - miny) / (maxy - miny) * height)

    image = Image.new("RGB", (width, height), "#f4f1e9")
    draw = ImageDraw.Draw(image)
    colors = {"campus": "#f0eee5", "greens": "#b8cda5", "waters": "#9cced8", "sports": "#d69a87", "surfaces": "#ddd7ca", "context_buildings": "#cfc9bd", "buildings": "#b9956d", "ways": "#a99f91"}

    def draw_geom(geometry, color):
        if geometry.geom_type == "Polygon":
            draw.polygon([px(c) for c in geometry.exterior.coords], fill=color, outline="#918879")
        elif geometry.geom_type == "LineString":
            draw.line([px(c) for c in geometry.coords], fill=color, width=2)

    for name in ("campus", "surfaces", "greens", "waters", "sports", "context_buildings", "buildings", "ways"):
        for feature in layers.get(name, []):
            draw_geom(shape(feature["geometry"]), colors.get(name, "#888"))
    image.save(path, "PNG")
    return {"path": str(path), "bounds": [minx, miny, maxx, maxy], "bytes": path.stat().st_size}

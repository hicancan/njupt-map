"""Connect the measured front edge to the existing plaza without moving the road."""
import argparse
import json
from pathlib import Path

from shapely import set_precision, union_all
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import transform

from src.map.authored import M_TO_WGS, load_layers, origin_of, project_local

SURFACE = "仙林/surfaces/039"


def forecourt(root):
    layers = load_layers(root, names=("campuses", "surfaces", "greens", "waters", "buildings", "sports"))
    o = origin_of(layers)
    local = lambda f: project_local(shape(f["geometry"]), o)
    # Conservative strip inside the licensed aerial and signed eye intersection.
    # Its south edge follows just behind the spherical bollard line, not the zebra.
    strip = Polygon([(39.86, -892.75), (78.16, -877.55), (78.12, -874.75),
                       (67.10, -874.55), (51.10, -874.70), (39.53, -875.10)])
    protected = []
    for name in ("greens", "waters", "buildings", "sports", "surfaces"):
        for f in layers[name]:
            # Consume preceding stone patches only. Later edge continuations
            # clip against this one, not the reverse after coordinate snapping.
            if not f["geometry"] or (name == "surfaces" and f["properties"]["id"] >= SURFACE):
                continue
            geom = local(f)
            if not geom.intersects(strip):
                continue
            protected.append(geom if name == "surfaces" else geom.buffer(.15))
    candidate = strip.difference(union_all(protected))
    if candidate.geom_type not in {"Polygon", "MultiPolygon"} or not 25 < candidate.area < 350:
        raise ValueError(f"unexpected stone apron extent: {candidate.area:.2f}")
    geom = set_precision(transform(lambda x, y, z=None: M_TO_WGS(x + o[0], y + o[1]), candidate), 1e-7)
    def coordinates(value):
        return [coordinates(v) for v in value] if isinstance(value, (tuple, list)) else round(value, 7)
    feature = mapping(geom)
    return {"type": "Feature", "geometry": {"type": feature["type"], "coordinates": coordinates(feature["coordinates"])},
            "properties": {"id": SURFACE, "name": "文苑路口球墩内侧石铺衔接段"}}


def update(root):
    file = root / "map/layers/surfaces.geojson"
    data = json.loads(file.read_bytes())
    data["features"] = sorted(
        [f for f in data["features"] if f["properties"]["id"] != SURFACE] + [forecourt(root)],
        key=lambda f: f["properties"]["id"],
    )
    file.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    update(args.root)

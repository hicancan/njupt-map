import runpy
from pathlib import Path
from shapely.geometry import Point, shape

from src.map.authored import load_layers, origin_of, project_local

ROOT = Path(__file__).resolve().parents[1]
RECIPE = runpy.run_path(str(ROOT / "bindings/campus-exterior/wenyuan/join_forecourt_stone.py"))


def test_forecourt_joins_the_signed_dry_stone_edge_not_the_carriageway():
    layers = load_layers(ROOT, names=("campuses", "surfaces", "buildings", "waters", "greens"))
    f = next(f for f in layers["surfaces"] if f["properties"]["id"] == "仙林/surfaces/039")
    assert f == RECIPE["forecourt"](ROOT)
    origin = origin_of(layers)
    local = lambda f: project_local(shape(f["geometry"]), origin)
    p = local(f)
    assert p.is_valid
    # Approximate back-projection from the registered eye, not survey points.
    assert all(p.distance(Point(x, z)) < .2 for x, z in (
        (63.069, -882.586), (62.199, -883.064), (62.605, -883.812), (61.478, -884.001)))
    for key in ("buildings", "waters", "greens"):
        assert all(p.intersection(local(v)).area < .001 for v in layers[key] if v["geometry"])
    assert p.distance(Point(62.068, -885.988)) > 1.0

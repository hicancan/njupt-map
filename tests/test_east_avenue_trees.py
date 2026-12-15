"""Release continuity: tree coordinates belong to the tree layer, not surface-cover classes."""
import json
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads((ROOT / path).read_bytes())["features"]


def test_east_avenue_anchors_are_independent_of_ground_class():
    trees = [f for f in load("twin/landscape/trees.geojson")
             if f["properties"]["id"].startswith("仙林/教学区东侧/树位/")]
    assert len(trees) == 252
    points = [shape(f["geometry"]) for f in trees]
    assert len({(point.x, point.y) for point in points}) == 252
    assert len({f["properties"]["id"] for f in trees}) == 252
    assert all({"species", "height_m", "crown_m", "seed"} <= f["properties"].keys()
               and not {"cover", "green", "greens"} & f["properties"].keys() for f in trees)
    wet_or_built = unary_union([shape(f["geometry"])
                                for layer in ("waters", "buildings")
                                for f in load(f"map/layers/{layer}.geojson")])
    assert not any(wet_or_built.intersects(point) for point in points)


def test_recovered_anchors_respect_current_independent_clearances():
    from src.map.authored import project_local, load_layers, origin_of
    from twinview_compile.planting import planting_zones

    layers = load_layers(ROOT)
    origin = origin_of(layers)

    def local(geometry):
        return project_local(geometry, origin)

    campus = unary_union([local(shape(f["geometry"])) for f in layers["campuses"]])
    path = ROOT / "twin/landscape"
    rules = json.loads((path / "ground.json").read_bytes())
    spec = json.loads((path / "planting.json").read_bytes())
    allowed, _ = planting_zones(layers, local, rules, spec, campus)
    for tree in load("twin/landscape/trees.geojson"):
        if tree["properties"]["id"].startswith("仙林/教学区东侧/树位/"):
            assert allowed.covers(local(shape(tree["geometry"]))), tree["properties"]["id"]

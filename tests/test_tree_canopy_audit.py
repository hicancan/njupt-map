"""The reviewed corrections are stable tree points, not ground tags."""
from collections import Counter
import csv
import json
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import unary_union

from src.map.authored import project_local, load_layers, origin_of
from twinview_compile.planting import planting_zones


ROOT = Path(__file__).resolve().parents[1]


def test_remaining_canopy_audit_has_one_safe_independent_point_per_row():
    landscape = ROOT / "twin/landscape"
    trees = json.loads((landscape / "trees.geojson").read_bytes())["features"]
    expected = {f["properties"]["id"]: f for f in trees if f["properties"]["id"].startswith("仙林/树位/")}
    with (ROOT / "bindings/land-cover/tree-canopy-audit.csv").open(encoding="utf-8", newline="") as src:
        rows = list(csv.DictReader(src))
    assert len(expected) == len(rows) == 244
    assert {r["tree_id"] for r in rows} == expected.keys()
    assert Counter(r["ground_cover"] for r in rows) == {"grass": 189, "unknown": 55}
    assert len({r["green_id"] for r in rows}) == 56
    assert len({r["live_chunk"] for r in rows}) == 19

    layers = load_layers(ROOT)
    origin = origin_of(layers)

    def local(geometry):
        return project_local(geometry, origin)

    campus = unary_union([local(shape(f["geometry"])) for f in layers["campuses"]])
    rules = json.loads((landscape / "ground.json").read_bytes())
    spec = json.loads((landscape / "planting.json").read_bytes())
    allowed, _ = planting_zones(layers, local, rules, spec, campus)
    for row in rows:
        tree = expected[row["tree_id"]]
        assert (row["legacy_planting_rule"], row["excluded_by"], row["decision"]) == ("green", "woodland_only", "restored")
        assert not {"cover", "green", "greens"} & tree["properties"].keys()
        assert tree["geometry"]["coordinates"] == [float(row[key]) for key in ("longitude", "latitude")]
        assert allowed.covers(local(shape(tree["geometry"])))
        assert all(float(row[k]) > 0 for k in ("road_fabric_m", "physical_paving_m", "entry_transition_m"))

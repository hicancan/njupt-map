"""Published ground cover is a physical classification, not re-digitized cartography."""
import hashlib
import json
from pathlib import Path

from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parents[1]


def data(layer):
    return json.loads((ROOT / f"map/layers/{layer}.geojson").read_text())["features"]


def test_cover_labels_preserve_all_boundaries_and_holes():
    # Geography entering this wave. A genuine later resurvey should update
    # the reviewed baseline explicitly rather than silently shifting a lake.
    samples = {
        "greens": (272, "ac931c58e080654c4789f41501358387bac66a72258e0c60e635a1c944615af7",
                   {"grass", "meadow", "scrub", "woodland"}),
        "waters": (29, "f89507bbbfbd982543c0c37c9cd13d15526789c84203698df8e3b02e80cd84c1",
                   {"water", "pond", "lake", "basin"}),
    }
    for layer, (count, digest, vocabulary) in samples.items():
        fs = data(layer)
        footprint = [(f["properties"]["id"], f["geometry"]) for f in fs]
        encoded = json.dumps(footprint, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        assert len(fs) == count and hashlib.sha256(encoded).hexdigest() == digest
        assert {f["properties"]["cover"] for f in fs if "cover" in f["properties"]} == vocabulary
        assert all("osm" not in f["properties"] for f in fs)
    assert json.loads((ROOT / "twin/landscape/planting.json").read_bytes())["greens"]["tree_covers"] == ["woodland"]


def test_water_classes_do_not_duplicate_the_single_physical_level():
    levels = {f["properties"]["water"]: f for f in data("terrain")
              if f["properties"]["kind"] == "water-level"}
    bodies = {f["properties"]["id"]: f for f in data("waters")}
    assert len(bodies) == len(levels) == 29 and levels.keys() == bodies.keys()
    for ident, water in bodies.items():
        assert not {"height", "height_m", "water_level_m", "bank_height_m"} & water["properties"].keys()
        assert shape(water["geometry"]).covers(Point(levels[ident]["geometry"]["coordinates"]))


def test_observation_receipts_and_classifications_are_complete():
    evidence = json.loads((ROOT / "bindings/land-cover/osm-matches.json").read_bytes())
    assert len(evidence["sources"]) == 3
    for filename, sha in evidence["sources"].items():
        assert hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == sha
    for layer in ("greens", "waters"):
        classes = {f["properties"]["id"]: f["properties"]["cover"]
                   for f in data(layer) if "cover" in f["properties"]}
        matches = evidence["matches"][layer]
        assert len({m["map_id"] for m in matches}) == len(matches) == len(classes)
        for m in matches:
            assert classes[m["map_id"]] == m["cover"] and m["version"] >= 1
            assert m["source"] in evidence["sources"]
            assert m["iou"] >= evidence["min_iou"] and m["boundary_hausdorff_m"] <= evidence["max_boundary_m"]


def test_ground_audits_do_not_count_hidden_support_as_visible_grass():
    import importlib.util
    import pytest
    spec = importlib.util.spec_from_file_location("surface_roles", ROOT / "bindings/land-cover/surface_roles.py")
    roles = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roles)
    manifest = {"ground_support": {"format": "heightfield-walk/1"}}
    assert roles.surface_role(4, manifest) == "physical"
    assert roles.surface_role(0, manifest) == roles.surface_role(0, {}) == "visual"
    assert roles.surface_role(1, manifest) == "coarse"
    for flags, m in ((4,{}), (5,manifest), (6,manifest), (4,{"ground_support":{"format":"unrecognized"}})):
        with pytest.raises(ValueError):
            roles.surface_role(flags,m)

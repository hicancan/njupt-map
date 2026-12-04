"""One observed common stair never implies an exterior or private-room route."""
import json
from pathlib import Path

from src.map.build_authored import OUT

ROOT = Path(__file__).resolve().parents[1]
BIND = ROOT / "bindings" / "6hao"


def read(path):
    return json.loads(path.read_bytes())


def test_fifth_floor_depiction_only_binds_to_fifth_floor_sources():
    evidence = read(BIND / "floor-5-circulation-evidence.json")
    assert evidence["schema"] == "indoor-public-circulation-evidence/1"
    assert set(evidence) == {"schema", "building", "floor", "evidence_kind", "source_inventory",
                             "sources", "depicted_shared_features", "registration", "site_access",
                             "published_geometry", "published_route"}
    assert evidence["floor"] == 5
    assert evidence["source_inventory"] == "source-inventory.json"
    inventory = read(BIND / evidence["source_inventory"])
    assert evidence["building"] == inventory["building"]
    assert evidence["sources"] == [item["file"] for item in inventory["source"] if item["floor"] == 5]
    assert evidence["depicted_shared_features"] == ["corridor", "stair_landing"]
    assert evidence["registration"] == "storey_local_similarity_checked_against_other_storeys"
    assert evidence["site_access"] == "not_verified"
    assert evidence["published_geometry"] is True
    assert evidence["published_route"] is False


def test_evidence_only_fifth_storey_keeps_existing_outdoor_targets_and_emits_no_indoor_route():
    report = read(BIND / "entrance-candidate-report.json")
    bid = read(BIND / "floor-5-circulation-evidence.json")["building"]
    expected = {row["existing_id"] for row in report["entrances"].values()}
    assert len(expected) == 8
    graph = read(OUT / "network.json")
    assert {key for key in graph["entrances"] if key.startswith(bid + "/")} == expected
    assert all(graph["nodes"][graph["entrances"][key]][2] == 0 for key in expected)
    assert all(len(n) < 5 or n[4] != bid for n in graph["nodes"])
    assert not any(key.startswith(bid + "/") for key in graph["room_targets"])

    for layer in ("floor_plates", "cores", "rooms", "room_doors"):
        for feature in read(ROOT / "map/layers" / (layer + ".geojson"))["features"]:
            owner = feature["properties"]["parent"]
            if layer == "floor_plates" and owner in {f"{bid}/{i}" for i in range(1, 6)}:
                # Storey-specific common stair lobbies are not whole-storey plates.
                assert feature["properties"]["coverage"] == "partial"
                continue
            if layer == "cores" and owner in {f"{bid}/{i}" for i in range(1, 6)}:
                assert feature["properties"]["shaft"] == "共用楼梯"
                assert feature["properties"]["kind"] == "stairs"
                continue
            assert owner != bid and not owner.startswith(bid + "/"), layer

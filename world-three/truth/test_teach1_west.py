"""Do not cut a door where a photo cannot identify the map entrance."""
import json
import os
from pathlib import Path

import pytest

from compile import Scene
from south_gate import build
from teach1_south import build_teach1


@pytest.fixture(scope="module")
def pack():
    if not os.getenv("GATE_PACK") or not os.getenv("GATE_PROFILE"):
        pytest.skip("set the Gate fixtures")
    return Path(os.environ["GATE_PACK"])


def test_west_windows_share_exact_storeys_without_assigning_a_portal(pack):
    scene = Scene(pack)
    south, both = build_teach1(scene), build_teach1(scene, include_west=True)
    assert south["openings"] == both["openings"]
    assert south["storeys_m"] == both["storeys_m"]
    assert {w["storey"] for w in both["west_openings"]} == {1,2,3,4,5}
    assert both["west_portal_status"] == "unplaced"
    assert both["groups"]["form/仙林/教1/175"] == south["groups"]["form/仙林/教1/175"]


def test_west_stage_uses_shared_ground_and_keeps_the_old_eye(pack, tmp_path):
    common = dict(round_hall=True, plaza_paving=True, teach1_south=True, west_booth=True)
    profile = Path(os.environ["GATE_PROFILE"])
    before, after = tmp_path/"before", tmp_path/"after"
    build(pack, profile, before, **common)
    build(pack, profile, after, teach1_west=True, **common)
    for key in ("camera.json","collision.json","context.json","author.json","round-hall.json"):
        assert (before/key).read_bytes() == (after/key).read_bytes()
    route = json.loads((after/"west-route.json").read_bytes())
    assert 105 < route["length_to_stop_m"] < 110
    assert route["ground_samples"] >= 200 and route["sample_spacing_m"] <= .5
    assert route["finish_offset_m"] == 2
    assert json.loads((after/"west-camera.json").read_bytes())["id"] == "teach1-west"

"""Exterior fixture must not silently cross water, void, a wall or the door."""
import json
import os
from pathlib import Path
import sys

import pytest
from shapely.geometry import Point, mapping

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from audit_teach2_approach import approach, audit
from south_gate import GateScene, build


@pytest.fixture(scope="module")
def outside(tmp_path_factory):
    if not os.getenv("GATE_PACK") or not os.getenv("GATE_PROFILE"):
        pytest.skip("set the Gate fixtures")
    pack, profile = (Path(os.environ[k]) for k in ("GATE_PACK","GATE_PROFILE"))
    out = tmp_path_factory.mktemp("zhi-xing-exterior")
    build(pack,profile,out,round_hall=True,plaza_paving=True,teach1_south=True,
          west_booth=True,teach1_west=True,teach2_south=True)
    ctx, hits = (json.loads((out/p).read_bytes()) for p in ("context.json","collision.json"))
    return GateScene(pack),ctx,hits


def test_same_truth_approach_stops_outside_door(outside):
    scene, ctx, hits = outside
    path, door = approach(scene)
    assert Point(path.coords[-1]).distance(door) == pytest.approx(2)
    qa = audit(scene,ctx,hits)
    assert qa["analytic_only"]
    assert qa["length_m"] == pytest.approx(35.225406,abs=.001)
    assert qa["support_uncovered_m2"] == 0
    assert qa["min_plan_clearance_to_modelled_obstruction_m"] > qa["audit_radius_m"]
    assert qa["centerline_material_length_m"]["grass"] > 0
    assert qa["max_centerline_seam_step_m"] < .001
    assert qa["centerline_profile_m"][0][0] == 0.
    assert qa["centerline_profile_m"][-1][0] == qa["length_m"]


def test_absent_surface_fails_even_with_valid_routes(outside):
    scene, ctx, hits = outside
    with pytest.raises(ValueError,match="unsupported ground"):
        audit(scene,{**ctx,"groups":[]},hits)


def test_head_height_intersection_fails(outside):
    scene, ctx, hits = outside
    path,_ = approach(scene)
    vol = dict(entity_id="test-cover",plan=mapping(path.interpolate(1).buffer(.15)),
               bottom_m=-14.25,top_m=-14.)
    with pytest.raises(ValueError,match="test-cover"):
        audit(scene,ctx,{"volumes":[*hits["volumes"],vol]})

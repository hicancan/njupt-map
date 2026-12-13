"""Keep a route to the outdoor fork, never straight-line to the hall or a door."""
import json
import os
from pathlib import Path
import sys

import pytest
from shapely.geometry import Point

from lecture_court import DOOR_SPUR, outline, trace
from south_gate import GateScene, build

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from audit_teach2_approach import audit, audit_walk_strip


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    if not os.getenv("GATE_PACK") or not os.getenv("GATE_PROFILE"):
        pytest.skip("set the Gate fixtures")
    pack, profile = [Path(os.environ[key]) for key in ("GATE_PACK","GATE_PROFILE")]
    stage = tmp_path_factory.mktemp("lecture")
    common = dict(round_hall=True,plaza_paving=True,teach1_south=True,west_booth=True,
                  teach1_west=True,teach2_south=True)
    for name,extended in (("plain",False),("extended",True)):
        build(pack,profile,stage/name,lecture_court=extended,**common)
    return GateScene(pack),stage


def test_low_block_and_outdoor_route_stay_separate(scenes):
    scene,_ = scenes
    path, segments, door, spur = trace(scene)
    assert len(segments) == 10
    assert DOOR_SPUR not in [key for key,*_ in segments]
    assert {kind for _,kind,_ in segments} == {"pedestrian","service"}
    assert Point(path.coords[-1]).distance(door) == pytest.approx(4.4919,abs=.01)
    assert path.length == pytest.approx(201.358308,abs=.001)
    assert not path.buffer(.35).intersects(scene.polygon(scene.lookup("buildings","仙林/特大教室")))
    assert outline(scene)["levels"] == 2


def test_extension_supports_outdoor_path_without_updating_the_fixed_stage(scenes):
    scene,root = scenes
    early,more = root/"plain",root/"extended"
    for name in ("camera.json","collision.json","teach2-camera.json","teach2-south.json",
                 "west-route.json","author.json","round-hall.json","teach1-south.json"):
        assert (early/name).read_bytes() == (more/name).read_bytes()
    assert not (early/"lecture-cameras.json").exists()
    assert set(json.loads((more/"lecture-cameras.json").read_bytes())) == {"lecture-east","lecture-court"}
    collisions = json.loads((more/"collision.json").read_bytes())
    base,new = [json.loads((where/"context.json").read_bytes()) for where in (early,more)]
    walk,_,_,_ = trace(scene)
    result = audit_walk_strip(scene,new,collisions,walk)
    assert result["support_uncovered_m2"] == 0
    assert result["max_centerline_seam_step_m"] < .001
    assert result["min_plan_clearance_to_modelled_obstruction_m"] > result["audit_radius_m"]
    assert audit(scene,base,collisions) == audit(scene,new,collisions)


def test_teach3_corner_reuses_the_last_leg_and_stays_outdoors(scenes):
    from audit_teach3_corner import corner, TEACH3

    scene, root = scenes
    walk, _, _, _ = trace(scene)
    route, junction, spur, door, east = corner(scene)
    assert list(route.coords) == list(walk.coords)[-1:-3:-1]
    assert junction.distance(door) == pytest.approx(5.722531, abs=1e-6)
    assert scene.polygon(scene.lookup("buildings", TEACH3)).distance(junction) > 2.8
    shell = scene.polygon(scene.lookup("building_forms", f"form/{TEACH3}/182"))
    assert shell.distance(junction) == pytest.approx(1.993367, abs=1e-6)
    assert shell.intersects(spur)
    assert not shell.intersects(route)
    base = root / "extended"
    context, collisions = [json.loads((base / f"{name}.json").read_bytes())
                           for name in ("context", "collision")]
    for segment in (route, east):
        result = audit_walk_strip(scene, context, collisions, segment)
        assert result["support_uncovered_m2"] == 0
        assert result["max_centerline_seam_step_m"] == 0
        assert set(result["centerline_material_length_m"]) == {"paving-grey"}
        assert result["min_plan_clearance_to_modelled_obstruction_m"] > .35

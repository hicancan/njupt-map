"""Check the source-registered south arc without assigning an unknown entrance."""
import os
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from compile import Scene
from round_hall import HALL, SHELLS, build_hall


@pytest.fixture(scope="module")
def hall():
    if not os.getenv("GATE_PACK"):
        pytest.skip("set the pinned Gate source pack")
    scene = Scene(Path(os.environ["GATE_PACK"]))
    return scene, build_hall(scene)


def test_form_ids_altitudes_and_no_portal_replacement(hall):
    scene, data = hall
    assert data["owner"] == HALL
    assert data["seat_m"] == scene.seat(HALL)
    expected = {f"form/{HALL}/{name}" for name in SHELLS}
    assert set(data["groups"]) == expected
    assert {"高层敞廊板", "南门门廊板", "南门方柱", "南门柱头"}.isdisjoint(SHELLS)
    for level in data["volumes"]:
        key = level["source_id"]
        original = scene.lookup("building_forms", key)
        props, plan = original["properties"], scene.polygon(original)
        assert level["base_m"] == scene.seat(HALL) + props["base"]
        assert level["top_m"] == scene.seat(HALL) + props["top"]
        points = {tuple(q) for group in data["groups"][key] for q in group["positions"]}
        assert min(z for _, _, z in points) == pytest.approx(level["base_m"])
        assert max(z for _, _, z in points) == pytest.approx(level["top_m"])
        assert all(plan.distance(Point(e,n)) <= .000002 for e,n,_ in points)


def test_three_main_ribbons_are_recessed_and_south_only(hall):
    scene, data = hall
    key = f"form/{HALL}/80"
    plan = scene.polygon(scene.lookup("building_forms", key))
    wall = {row["material"]: row["positions"] for row in data["groups"][key]}
    glass = wall["round-hall-pane"]
    # Three mapped main storeys, each partitioned into three glass rows.
    assert len({z for _,_,z in glass}) == 18
    trim = wall["round-hall-frame"]
    assert min(z for _,_,z in trim) == min(z for _,_,z in glass)
    assert max(z for _,_,z in trim) == max(z for _,_,z in glass)
    # The visible rails protrude slightly from the glass into the modeled inset.
    low, high = min(z for _,_,z in glass), max(z for _,_,z in glass)
    assert any(.19 < plan.boundary.distance(Point(e,n)) < .219
               for e,n,z in trim if low < z < high)
    assert max(n for _,n,_ in glass) < plan.centroid.y
    # At the southwest corner the neighboring chord can be nearer than the panel normal.
    assert all(plan.boundary.distance(Point(e,n)) >= .21 for e,n,_ in glass)
    assert set(row["material"] for row in data["groups"][f"form/{HALL}/82"]) == {"facade-oxide-orange"}


def test_all_authored_triangles_have_extent_and_uv(hall):
    _, data = hall
    for parts in data["groups"].values():
        for p in parts:
            assert len(p["uv"]) == len(p["positions"])
            a, b, c = np.asarray(p["positions"]).reshape(-1,3,3).transpose(1,0,2)
            assert np.min(np.linalg.norm(np.cross(b-a,c-a),axis=1)) > 1e-7

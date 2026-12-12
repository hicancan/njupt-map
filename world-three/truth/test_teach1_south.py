"""Guard the mapped wing, not window dimensions guessed from the photograph."""
import os
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from compile import Scene
from teach1_south import TEACH1, build_teach1


@pytest.fixture(scope="module")
def scene_data():
    if not os.getenv("GATE_PACK"):
        pytest.skip("set the pinned Gate source pack")
    scene = Scene(Path(os.environ["GATE_PACK"]))
    return scene, build_teach1(scene)


def test_windows_use_each_of_five_registered_storeys(scene_data):
    scene, data = scene_data
    props = scene.lookup("buildings", TEACH1)["properties"]
    levels = data["storeys_m"]
    assert len(levels) == props["levels"]+1 == 6
    assert np.diff(levels) == pytest.approx(props["storey_heights_m"])
    openings = data["openings"]
    assert {r["storey"] for r in openings} == set(range(1,6))
    assert len(openings) == 5 * len({tuple(r["centre_en"]) for r in openings})
    seat = data["seat_m"]
    for row in openings:
        index = row["storey"] - 1
        assert seat+levels[index] < row["sill_m"] < row["head_m"] < seat+levels[index+1]


def test_glazing_stays_recessed_and_only_on_south_face(scene_data):
    scene, data = scene_data
    key = f"form/{TEACH1}/174"
    expected = scene.polygon(scene.lookup("buildings", TEACH1))
    groups = data["groups"][key]
    glass = [Point(e,n) for group in groups if group["material"].startswith("glass")
             for e,n,_ in group["positions"]]
    assert len(glass) > 100
    assert all(expected.covers(p) and expected.exterior.distance(p) > .4 for p in glass)
    assert all(p.y < expected.bounds[1]+3 for p in glass)


def test_registered_roof_footprint_and_open_courtyard(scene_data):
    scene, data = scene_data
    key = f"form/{TEACH1}/175"
    form = scene.lookup("building_forms", key)
    plan = scene.polygon(form)
    assert len(plan.interiors) == 1
    triangles = []
    seat = data["seat_m"]
    for mesh in data["groups"][key]:
        points = np.asarray(mesh["positions"]).reshape(-1,3,3)
        assert np.min(points[...,2]) >= seat+form["properties"]["base"]-.000001
        assert np.max(points[...,2]) <= seat+form["properties"]["top"]+.000001
        assert all(plan.distance(Point(*q[:2])) < .000002 for q in points.reshape(-1,3))
        if mesh["material"] == "roof-membrane":
            triangles.extend(points)
    assert triangles
    from shapely.geometry import Polygon
    assert sum(Polygon(t[:,:2]).area for t in triangles) == pytest.approx(plan.area)

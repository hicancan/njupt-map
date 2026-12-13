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
    rows = [[r for r in openings if r["storey"] == k] for k in range(1,6)]
    assert all(len(row) == len(rows[0]) for row in rows)
    assert all(len({tuple(r["centre_en"]) for r in row}) == len(row) for row in rows)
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


def test_south_openings_read_as_pairs_below_a_recessed_gallery(scene_data):
    _, data = scene_data
    middle = [r for r in data["openings"] if r["storey"] == 3]
    top = [r for r in data["openings"] if r["storey"] == 5]
    def gaps(row):
        return [b["span_m"][0]-a["span_m"][1] for a,b in zip(row,row[1:])
                if b["span_m"][0] > a["span_m"][1]]

    assert len(middle) > 5 and all(r["panes"] == 3 for r in middle + top)
    lower = gaps(middle)
    # Wider piers separate pairs; narrow members split each pair.
    assert min(lower) == pytest.approx(.40, abs=2e-6)
    assert max(lower) == pytest.approx(1.16, abs=2e-6)
    assert lower[:4] == pytest.approx([.40, 1.16, .40, 1.16], abs=2e-6)
    assert gaps(top) == pytest.approx([.50]*len(gaps(top)), abs=2e-6)


def test_end_wall_grid_is_recessed_on_the_east_end_of_the_south_facade(scene_data):
    scene, data = scene_data
    key = f"form/{TEACH1}/174"
    face, = [m for m in data["groups"][key] if m["material"] == "paint-navy"]
    vertices = np.asarray(face["positions"]).reshape(-1,6,3)
    assert len(vertices) == 5*3*3
    a = np.array([-26.173, -750.686])
    b = np.array([28.755, -749.006])
    u = (b-a)/np.linalg.norm(b-a)
    v = np.array([-u[1], u[0]])
    assert ((vertices[..., :2]-b) @ v) == pytest.approx(np.full((45,6), .10), abs=.001)
    assert np.max((vertices[..., :2]-b) @ u) < 0
    assert np.min((vertices[..., :2]-b) @ u) > -3.05
    assert np.diff(np.sort(np.unique(np.round(vertices[...,2],5)))).min() > .19
    for row, floor in zip(vertices.reshape(5,9,6,3), data["storeys_m"]):
        assert np.min(row[...,2])-data["seat_m"]-floor == pytest.approx(1.20,abs=2e-6)

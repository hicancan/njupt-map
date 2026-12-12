"""The bigger blue pane is a finish on the blind east recess, not a door."""
import os
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from compile import Scene, ROOT
from west_gatehouse import west_gatehouse_finish
from src.map.gatehouses import gatehouses


@pytest.mark.skipif(not os.getenv("GATE_PACK"), reason="set pinned Gate fixture")
def test_booth_finish_adds_blue_area_inside_the_existing_plan():
    scene = Scene(Path(os.environ["GATE_PACK"]))
    house, = gatehouses(ROOT, scene.layers, scene.local)
    model, uv, finishes = west_gatehouse_finish(scene, house)
    opaque = np.asarray(model["booth-ivory-square"])
    assert np.array_equal(opaque, np.asarray(house.surfaces["tile-white"]))
    assert finishes["booth-ivory-square"]["pattern"]["size_m"] == [.06, .06]
    assert all("emission" not in recipe for recipe in finishes.values())
    assert set(model) == set(uv)
    assert all(len(vertices)==len(uv[k]) for k,vertices in model.items())
    glass = np.asarray(model["booth-reflecting-blue"])
    prev = np.asarray(house.surfaces["glass-blue"])
    assert np.array_equal(glass[:len(prev)], prev)

    def area(tris):
        a,b,c = np.asarray(tris).reshape(-1,3,3).transpose(1,0,2)
        return np.linalg.norm(np.cross(b-a,c-a),axis=1).sum()/2

    assert area(glass) > 2*area(prev)
    assert all(house.plan.covers(Point(e,n)) for e,n,_ in glass[len(prev):])
    assert np.max(glass[:,2]) == pytest.approx(3.50)

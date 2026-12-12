import json

import numpy as np
import pytest
from shapely.geometry import Point

from src.map.authored import ROOT,load_layers,origin_of,project_local
from src.map.paving_inlays import turns
from src.world.landmarks import packed_inlay


def scene():
    layers = load_layers(ROOT,names=("campuses","ways"))
    origin = origin_of(layers)
    mats = json.loads((ROOT/"twin/vocabulary/materials.json").read_bytes())
    return layers,lambda g:project_local(g,origin),mats


def test_turn_surfaces_leave_through_route_and_fork_center_open():
    turn, = turns(ROOT,*scene())
    field,edge = (face for _,face in turn.faces)
    assert turn.route_finish and turn.surface == "仙林/way/1085"
    assert field.intersection(edge).area < 1e-7
    assert field.union(edge).symmetric_difference(turn.footprint).area < 1e-7
    assert field.covers(Point(67,-506.55))
    assert not edge.covers(Point(67,-506.55))
    assert not turn.footprint.covers(Point(62.3,-506.9))


def test_turn_only_dresses_existing_support_no_vertical_faces_or_collision():
    turn, = turns(ROOT,*scene())
    result = packed_inlay(turn,-15,lambda x,z,h:h == -15)
    assert [k for k,_ in result] == ["paving-grey","granite-grey"]
    assert all(np.allclose(a[:,2],.009) for _,a in result)
    with pytest.raises(ValueError,match="insufficient dry paved bearing"):
        packed_inlay(turn,-15,lambda *_:False)

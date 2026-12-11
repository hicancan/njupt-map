import pytest
import numpy as np
from shapely.geometry import LineString, box

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.gatehouses import Gatehouse, gatehouses
from src.world.landmarks import shaped_rooms, write_tiled_obj


def test_low_west_guardroom_leaves_both_west_portal_walks_and_water_clear():
    layers = load_layers(ROOT,names=("campuses","waters","ways"))
    origin = origin_of(layers)
    unit, = gatehouses(ROOT,layers,lambda g:project_local(g,origin))
    assert unit.name == "仙林/南门/西门房"
    assert 80 < unit.plan.area < 82
    for x in (48.5,49.5):
        assert unit.plan.distance(LineString(((x,-829.5),(x,-689.5)))) > 6
    assert set(unit.surfaces) == {"tile-warm-grey","tile-white","stone-dark-grey","glass-blue"}
    assert unit.surfaces.keys() == unit.uv_m.keys()
    assert all(len(xyz) == len(unit.uv_m[k]) for k,xyz in unit.surfaces.items())
    levels = {y for xyz in unit.surfaces.values() for _,_,y in xyz}
    assert min(levels) == 0 and max(levels) == pytest.approx(4.62)
    assert all(unit.plan.buffer(1e-8).covers(g) for g,_,_ in unit.volumes)


def test_packed_guardroom_keeps_the_sunken_roof_distinct_from_the_rim():
    p = box(.10,.10,2.90,2.90)
    rim = box(.10,.10,.25,2.90)
    unit = Gatehouse("sample",p,{},((p,0,2.35),(rim,2.35,2.60)))
    output = {tuple(node):boxes for node,boxes in shaped_rooms(unit,-17,lambda *_:True,lambda _:True)}
    assert any(b[1] == -.5 for b in output[1,-16,1])
    assert max(b[4] for b in output[1,-14,1]) == -.15 # roof deck centre
    assert max(b[4] for b in output[0,-14,1]) == .10 # higher rim, no collidable upper air in centre
    for can_bear,clear,error in ((False,True,"level dry bearing"),(True,False,"existing packed node")):
        with pytest.raises(ValueError,match=error):
            shaped_rooms(unit,-17,lambda *_:can_bear,lambda _:clear)


def test_tiled_mesh_keeps_metric_uvs_and_hard_normals_across_shared_corner(tmp_path):
    out = tmp_path/"m.obj"
    rows = {
        "tile-warm-grey": [[(0,0,0),(2,0,0),(0,0,1)]],
        "tile-white": [[(0,0,0),(0,0,1),(0,1,0)]],
    }
    uvs = {
        "tile-warm-grey": [[(0,0),(2,0),(0,1)]],
        "tile-white": [[(0,0),(0,1),(1,0)]],
    }
    assert write_tiled_obj(out,rows,(0,0,0),uvs) == (2,["tile-warm-grey","tile-white"])
    lines = out.read_text().splitlines()
    assert [x for x in lines if x.startswith("g ")] == ["g tile-warm-grey","g tile-white"]
    assert "vt 2.00000 0.00000" in lines  # two metres must not be wrapped/clamped per vertex
    faces = [l.split()[1:] for l in lines if l.startswith("f ")]
    assert faces[0][0][:1]==faces[1][0][:1]  # drawings share the old corner vertex
    assert faces[0][0][-1:]!=faces[1][0][-1:]  # the old rounded corner must not share a normal
    normals = [list(map(float,l.split()[1:])) for l in lines if l.startswith("vn ")]
    assert np.allclose(np.linalg.norm(normals,axis=1),1.)
    assert np.dot(*normals) == 0

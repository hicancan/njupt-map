import pytest
import numpy as np
from shapely.geometry import LineString, Point, box

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.gatehouses import Gatehouse, _render, gatehouses
from src.world.landmarks import shaped_rooms, write_tiled_obj


def test_low_west_guardroom_leaves_both_west_portal_walks_and_water_clear():
    layers = load_layers(ROOT,names=("campuses","waters","ways"))
    origin = origin_of(layers)
    unit, = gatehouses(ROOT,layers,lambda g:project_local(g,origin))
    assert unit.name == "仙林/南门/西门房"
    assert 80 < unit.plan.area < 82
    for x in (48.5,49.5):
        assert unit.plan.distance(LineString(((x,-829.5),(x,-689.5)))) > 6
    assert set(unit.surfaces) == {"tile-white","stone-dark-grey","glass-blue","paint-dusty-blue","alu-grey"}
    assert unit.surfaces.keys() == unit.uv_m.keys()
    assert all(len(xyz) == len(unit.uv_m[k]) for k,xyz in unit.surfaces.items())
    levels = {y for xyz in unit.surfaces.values() for _,_,y in xyz}
    assert min(levels) == 0 and max(levels) == pytest.approx(4.62)
    assert all(unit.plan.buffer(1e-8).covers(g) for g,_,_ in unit.volumes)


def test_profiled_gatehouse_has_air_reveal_solids_and_closed_glass_at_one_scale():
    import json
    spec, = json.loads((ROOT/"twin/landscape/gatehouses.json").read_bytes())
    unit = _render(spec,(1,0,0,1,0,0))
    occupancy = lambda x,n,y:any(low <= y < high and p.covers(Point(x,n)) for p,low,high in unit.volumes)
    # Cut, lintel, and back of tall frame; no through door in this witness.
    assert not occupancy(-19.20,-2.1,2.) and occupancy(-19.20,-2.1,3.7)
    assert occupancy(-19.65,-2.1,2.) and occupancy(-20.2,-2.1,2.)
    # North niche stops behind its reveal and retains a masonry threshold.
    assert not occupancy(-15.6,2.1,1.5) and occupancy(-15.9,2.1,1.5)
    assert occupancy(-15.6,2.1,.07)
    # The inset blue surface is on two faces of the SOUTH annex only.
    lit = np.asarray(unit.surfaces["glass-blue"])
    assert set(lit[:,2]) == {1.,2.51}
    assert lit[:,1].max() < -.1
    assert np.any(np.isclose(lit[:,0],-17.2-.16+.012))
    assert np.any(np.isclose(lit[:,1],-1.98+.16-.012))
    assert occupancy(-17.38,-1.25,1.5) and not occupancy(-17.24,-1.25,1.5)
    assert set(np.asarray(unit.surfaces["paint-dusty-blue"])[:,2]) == {.07,1.,2.51,2.79}
    assert all(p.area>0 and hi>lo for p,lo,hi in unit.volumes)

    # A fault in authored dimensions must fail at generation, not produce a
    # false entry or leave an invisible obstruction in the public ground.
    spec["rooms"][0]["recesses"][0]["depth_m"] = 1.3
    with pytest.raises(ValueError,match="escapes its frame"):
        _render(spec,(1,0,0,1,0,0))


def test_unprofiled_rooms_keep_existing_closed_plane_and_outline():
    spec = {"id":"unprofiled","wall":"warm","trim":"white","roof":"dark","glazing":"blue",
            "rooms":[{"bounds_m":[0,0,3,4],"deck_m":2.8,"rim_m":.2,"window_faces":["south"]}]}
    unit = _render(spec,(1,0,0,1,0,0))
    assert set(unit.surfaces) == {"warm","white","dark","blue"}
    assert unit.plan.equals(box(0,0,3,4))
    assert [(lo,hi) for _,lo,hi in unit.volumes] == [(0,2.8),*[(2.8,3.)]*4]
    assert {n for _,n,_ in unit.surfaces["blue"]} == {-.015}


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

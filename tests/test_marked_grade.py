
from PIL import Image
import pytest
from shapely.geometry import box

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.road_markings import authored_crossings, crossing
from src.world.marked_grade import ink_mask, ink_tile, settle_dry_join, settled_tops


def test_authored_crossing_is_witnessed_long_axis_not_the_external_place():
    layers=load_layers(ROOT,names=("campuses","places"))
    origin=origin_of(layers)
    item,=authored_crossings(ROOT,layers,lambda g:project_local(g,origin))
    assert item.key=="仙林/南门车行口/斑马线"
    assert item.axis.length==pytest.approx(81.3,abs=.1)
    assert len(item.stripes)==85
    assert item.publish_paint is False
    assert item.grade_join.area==pytest.approx(21)
    assert all(abs(bar.area-4.02*.45)<1e-8 for bar in item.stripes)
    assert item.axis.bounds==(pytest.approx(24.1,abs=.1),pytest.approx(-905.85,abs=.1),
                             pytest.approx(100.22,abs=.1),pytest.approx(-877.26,abs=.1))


def test_paint_shares_top_face_uv_lookups():
    base=Image.new("RGB",(64,64),(9,10,11))
    color=(222,223,224)
    q=ink_mask(box(4,9,4.25,9.25),4,9)
    assert q.bit_count()==4
    painted=ink_tile(base,q,color)
    assert painted.getpixel((3,55))==color
    assert painted.getpixel((3,10))==base.getpixel((3,10))
    assert painted.getpixel((30,55))==base.getpixel((30,55))
    assert base.getpixel((3,55))!=color


def test_grade_cannot_invent_an_unanchored_or_unjoinable_envelope():
    s=lambda p: -132 if p[0]<1 else -124
    dry=lambda p:p[1]==0
    target=lambda p:-128
    cols={(x,0):0 for x in (0,1)}
    assert settled_tops(cols,s,dry,target)=={(0,0):-129,(1,0):-127}
    with pytest.raises(ValueError,match="cannot join"):
        settled_tops({(0,0):0},s,dry,target)


def test_approach_envelope_uses_tighter_joins_without_raising_grass():
    centers={(x,0):0 for x in range(1,6)}
    road=lambda p:p[1]==0
    prior=lambda p: 0 if p[0]<=2 else 6
    ideal=lambda p:prior(p)
    dry_lanes={(x,0) for x in range(7)}
    tied=settled_tops(centers,prior,road,ideal,dry_lanes)
    heights=[0]+[tied[x,0] for x in range(1,6)]+[6]
    assert heights==list(range(7))



def test_dry_join_preserves_fixed_boundary_and_can_move_both_dry_hosts():
    # In a 2D interior, original default sod and adjacent asphalt differ by three ticks.
    cells={(0,0):0,(0,1):0,(1,0):0,(1,1):0}
    def before(q):
        x,z=q
        if x==0 and z in (0,1): return -132
        if x==1 and z in (0,1): return -129
        return -131 if x<=0 else -130
    out=settle_dry_join(cells,before,lambda _: -130,lambda p: 2 if p[0]==0 else 1)
    assert out=={(0,0):-130,(0,1):-130,(1,0):-130,(1,1):-130}
    bad=lambda p: -132 if p[0]<1 else -128
    with pytest.raises(ValueError,match="unchanged grade"):
        settle_dry_join(cells,bad,bad,lambda _:1)


def test_rejects_grade_join_outside_authorized_crossing():
    record=dict(id="test",anchor="site",ends_m=[[0,0],[20,0]],span_m=2,paint_m=.4,
                fraction=[0,1],dry_grade_radius_m=4,dry_grade_join_m=[[2,7],[3,7],[3,9],[2,9]])
    with pytest.raises(ValueError,match="outside evidenced crossing"):
        crossing(record,{"site":(0,0)})

"""Use the ordinary build order; the shared grade must leave actual steps intact."""
import json
import math

from src.map.authored import ROOT
from src.world.audit import read_columns
from src.world.build import build
from src.world.grade_mesh import reconstruct, substeps


def test_continuous_apron_vertex_owns_both_edges_and_keeps_the_toe():
    # Sloping slab with a flat foot and a dry boundary tied to the existing
    # grade. The join cannot turn into two independently rounded faces.
    patch = reconstruct({(0,0):0,(1,0):2,(0,1):1,(1,1):2},
                        lambda p: -1 if p[0] == -1 else None, {(1,0),(1,1)}, 3)
    a, b, c, d = (patch[key][0] for key in ((0,0),(1,0),(0,1),(1,1)))
    assert (a[1],a[2]) == (b[0],b[3])
    assert (a[3],a[2]) == (c[0],c[1])
    assert (b[3],b[2]) == (d[0],d[1])
    assert (a[0],a[3]) == (-4,-4)
    assert b == d == (8,8,8,8)
    assert len(substeps(a)) == 16


def test_library_approach_keeps_true_flight_and_joins_both_seams(tmp_path):
    build(ROOT, tmp_path/'world', None, exterior_steps=True)
    mod=tmp_path/'world/mods/campus'
    head,p=read_columns(mod, False)
    entry=json.loads((mod/'entry_steps.json').read_bytes())
    overlay=json.loads((mod/'finished.json').read_bytes())
    def support(y, spec):
        if len(spec) == 4:
            return y+spec[1]/8-.5
        samples=substeps(spec[5])
        return y+max(samples[j*4+i] for j in (1,2) for i in (1,2))/32

    cells={(x,z):support(y,overlay['nodes'][name]) for x,z,y,name in overlay['columns']}
    cuts={(x,z) for x,z,*_ in entry['clearance']}
    assert cuts.isdisjoint(cells)

    def physical_top(x,z):
        return cells.get((x,z),int(p['ground'][z-head['z0'],x-head['x0']])+.5)

    y_at_27=physical_top(27,-194)
    assert abs(y_at_27-physical_top(28,-194)) <= .125
    assert max(abs(physical_top(x,-194)-physical_top(x+1,-194)) for x in range(24,50)) <= .375
    # The broad paved apron is not owned by the width of a navigation
    # witness. Across the flight frontage there may not be a trench.
    profiles, colliders={},{}
    for x,z,y,k in overlay['columns']:
        v=overlay['nodes'][k]
        profiles[x,z]=tuple(y+t/32 for t in v[5]) if len(v)==6 else (support(y,v),)*4
        colliders[x,z]=tuple(y+t/32 for t in substeps(v[5])) if len(v)==6 else (support(y,v),)*16
        if len(v)==6:
            assert (mod/'models'/f'{v[4]}.obj').is_file()
    for x in range(38,51):
        for z in range(-207,-179):
            a=profiles.get((x,z),(physical_top(x,z),)*4)
            b=profiles.get((x,z+1),(physical_top(x,z+1),)*4)
            assert (a[3],a[2]) == (b[0],b[1])
            # Slope measured centre-to-centre isn't a step. Compare the
            # collision planes immediately to both sides of the actual edge.
            sa=colliders.get((x,z),(physical_top(x,z),)*16)
            sb=colliders.get((x,z+1),(physical_top(x,z+1),)*16)
            assert max(abs(sa[12+i]-sb[i]) for i in range(4)) <= .0625

    geometry=entry['sources']['仙林/图书馆/西入口台阶']
    assert geometry['count']==36
    assert math.isclose(geometry['rise_m'],.145)
    assert math.isclose(physical_top(50,-194),geometry['base_m'])
    assert cells[55,-722] > -17  # another authored grade producer is not overwritten

"""Use the ordinary build order; the shared grade must leave actual steps intact."""
import json
import math

from src.map.authored import ROOT
from src.world.audit import read_columns
from src.world.build import build


def test_library_approach_keeps_true_flight_and_joins_both_seams(tmp_path):
    build(ROOT, tmp_path/'world', None, exterior_steps=True)
    mod=tmp_path/'world/mods/campus'
    head,p=read_columns(mod, False)
    entry=json.loads((mod/'entry_steps.json').read_bytes())
    overlay=json.loads((mod/'finished.json').read_bytes())
    cells={(x,z):y-.5+overlay['nodes'][name][1]/8 for x,z,y,name in overlay['columns']}
    cuts={(x,z) for x,z,*_ in entry['clearance']}
    assert cuts.isdisjoint(cells)

    def physical_top(x,z):
        return cells.get((x,z),int(p['ground'][z-head['z0'],x-head['x0']])+.5)

    y_at_27=physical_top(27,-194)
    assert abs(y_at_27-physical_top(28,-194)) <= .125
    assert max(abs(physical_top(x,-194)-physical_top(x+1,-194)) for x in range(24,50)) <= .375
    # The broad paved apron is not owned by the width of a navigation
    # witness. Across the flight frontage there may not be a trench.
    for x in (38, 40, 43, 45, 47, 48, 49, 50):
        across=[physical_top(x,z) for z in range(-207,-178)]
        assert max(abs(a-b) for a,b in zip(across,across[1:])) <= .125

    geometry=entry['sources']['仙林/图书馆/西入口台阶']
    assert geometry['count']==36
    assert math.isclose(geometry['rise_m'],.145)
    assert math.isclose(physical_top(50,-194),geometry['base_m'])
    assert cells[55,-722] > -17  # another authored grade producer is not overwritten

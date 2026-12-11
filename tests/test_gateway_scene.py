"""Use the authored basin, not scene-image coordinates or a guessed water plane."""
import math
from shapely.geometry import Point

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.gateway_scene import basin_walls


def test_south_gate_wall_fits_its_water_and_leaves_the_west_exit():
    layers=load_layers(ROOT,names=('campuses','waters','terrain'))
    origin=origin_of(layers)
    wall,=basin_walls(ROOT,layers,lambda g:project_local(g,origin))
    assert wall.basin.contains(wall.plan)
    assert wall.plan.distance(Point(49.5,-810.5))>.31
    assert 1.5<wall.height<1.85 and math.isclose(wall.water_level,-18.)
    assert set(wall.surfaces)=={'granite-charcoal-polished','stone-dark-grey','lettering-brass'}
    assert len(wall.surfaces['lettering-brass'])<7200
    assert min(y for _,_,y in wall.surfaces['lettering-brass'])>0

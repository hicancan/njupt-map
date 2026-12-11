"""Use the authored basin, not scene-image coordinates or a guessed water plane."""
import math
from shapely.geometry import Point, shape
from twinview_compile.building import Built

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.gateway_scene import basin_walls, portal_mesh, portal_specs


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


def test_south_portal_round_cladding_uses_all_eight_existing_shaft_centres():
    layers=load_layers(ROOT,names=('campuses','building_forms'))
    origin=origin_of(layers)
    spec,=portal_specs(ROOT).values()
    forms={}
    for row in layers['building_forms']:
        p=row['properties']
        if p['id'] not in (spec['shafts'],spec['canopy']):
            continue
        g=project_local(shape(row['geometry']),origin)
        forms[p['id']]=[(poly,p['base'],p['top']) for poly in getattr(g,'geoms',(g,))]
    out=Built(spec['owner'])
    spans=portal_mesh(out,spec['owner'],spec,forms)
    assert len(spans)==8
    positions=out.unique['alu-grey'].positions
    assert min(y for _,_,y in positions)==0
    assert max(y for _,_,y in positions)==12.88
    for poly,_,_ in spans:
        cx,cz=poly.centroid.coords[0]
        points=[(x,z) for x,z,y in positions if math.hypot(x-cx,z-cz)<.9 and y==0]
        radius=max(math.hypot(x-cx,z-cz) for x,z in points)
        assert .54 < radius < .65
    reveal=out.unique['paint-grey'].positions
    assert max(y for _,_,y in reveal)==forms[spec['canopy']][0][1]

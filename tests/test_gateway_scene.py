"""Place world details on the same authored basin and portal as the map."""
from copy import deepcopy
import math
import numpy as np
import pytest
from shapely import union_all
from shapely.geometry import Point, box, shape
from twinview_compile.building import Built

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.gateway_scene import CanopyMember, CanopySoffit, basin_walls, canopy_soffit, portal_mesh, portal_specs
from src.world.grid import Grid
from src.world.landmarks import packed_soffit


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


def _mapped_portal():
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
    return spec, forms


def test_south_portal_round_cladding_uses_all_eight_existing_shaft_centres():
    spec, forms = _mapped_portal()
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
    assert min(y for _,_,y in reveal)==pytest.approx(12.82)
    tall=deepcopy(spec)
    tall["reveal_height_m"]=.4
    with pytest.raises(ValueError, match="thin return"):
        portal_mesh(Built(spec['owner']), spec['owner'], tall, forms)


def test_canopy_volume_keeps_one_deep_center_and_framed_wings_inside_the_same_roof():
    spec, forms = _mapped_portal()
    soffit = canopy_soffit(spec, forms)
    field, carriers, ribs = ([m for m in soffit.members if m.role == role]
                              for role in ("field", "carrier", "wing-rib"))
    assert (soffit.low, soffit.high) == (13.1, 14.03)
    assert all(soffit.host.covers(m.plan) for m in soffit.members)
    center = union_all([m.plan for m in field])
    assert center.geom_type == "Polygon"  # tile edges are not ceiling slots
    assert 278 < center.area < 288
    assert len(carriers) == 4 and len(ribs) == 36
    assert all(center.intersection(m.plan).area < 1e-6 for m in ribs)
    assert all(carriers[i].plan.intersects(r.plan) for i in range(4)
               for r in ribs[i//2::2])
    assert soffit.host.area > center.area and max(m.depth for m in soffit.members) == .27
    assert sum(len(row)//3 for row in soffit.surfaces().values()) <= 450
    invalid = deepcopy(spec)
    invalid["underside"]["carrier_drop_m"] = 1.4
    with pytest.raises(ValueError, match="without deepening its fascia"):
        canopy_soffit(invalid, forms)


def test_runtime_soffit_seats_below_only_a_packed_dominant_roof():
    section = CanopySoffit(box(0,0,4,3), 13.1, 14.03, (
        CanopyMember("field", "stone-dark-grey", box(.1,.1,3.9,2.9), .018),
        CanopyMember("wing-rib", "paint-grey", box(.1,.1,3.9,.4), .13),
        CanopyMember("carrier", "stone-dark-grey", box(1,.1,1.25,2.9), .22),
    ))
    grid = Grid(0,0,4,3)
    owners = np.full((3,4), 7, dtype=int)
    lower = np.full((3,4), -5, dtype=int)
    upper = np.full((3,4), -4, dtype=int)
    seated = packed_soffit(section, grid, owners, lower, upper, 7, -19)
    levels = sorted({y-18.5 for rows in seated.values() for _,_,y in rows})
    assert np.allclose(levels, [-5.72,-5.63,-5.518,-5.475])
    lower[:,3] = 2
    upper[:,3] = 3
    clipped = packed_soffit(section, grid, owners, lower, upper, 7, -19)
    assert max(x for rows in clipped.values() for x,_,_ in rows) == 3
    lower[:2] -= 12
    with pytest.raises(ValueError, match="needs a dominant authored packed canopy"):
        packed_soffit(section, grid, owners, lower, upper, 7, -19)

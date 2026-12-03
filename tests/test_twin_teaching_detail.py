"""Second-pass material families, roof detailing and shared courtyard geometry."""
from copy import deepcopy
import math

import numpy as np
import pytest
from shapely.geometry import Polygon, box

from twinview_compile.building import Built, fit_parapet_cap
from twinview_compile.courtyard import courtyard_surfaces
from twinview_compile.materials import resolve_wall_tones, wall_material
from twinview_compile.planting import court_polygons
from twinview_compile.teaching_components import roof_riser, roof_service_frame, roof_unit_row


def test_dual_buildings_share_one_material_tone_without_changing_base():
    wall = {'base_color': '#AEA7A0', 'roughness': .55, 'metallic': 0,
            'emission': None, 'pattern': {'kind': 'tile', 'joint_color': '#999188', 'joint_m': .006}}
    m = {'tile-warm-grey': deepcopy(wall)}
    g = {'first': {'wall': 'tile-warm-grey', 'wall_tone': -1},
         'second': {'wall': 'tile-warm-grey', 'wall_tone': -1},
         'original': {'wall': 'tile-warm-grey'}}
    compiled = resolve_wall_tones(m, g)
    id_ = compiled['first']['wall']
    assert id_ == compiled['second']['wall'] and len(m) == 2
    assert compiled['original']['wall'] == 'tile-warm-grey'
    assert m['tile-warm-grey'] == wall
    assert m[id_]['base_color'] != wall['base_color']
    assert m[id_]['pattern']['joint_color'] != wall['pattern']['joint_color']
    assert m[id_]['pattern']['joint_m'] == wall['pattern']['joint_m']
    assert m[id_]['emission'] is None and m[id_]['roughness'] == wall['roughness']
    for bad in (-3, True, 1.0):
        with pytest.raises(ValueError):
            wall_material(m, 'tile-warm-grey', bad)


def test_roof_pieces_retained_as_open_assemblies_and_proper_heights():
    riser = roof_riser(dict(w_m=5, d_m=5, h_m=4.1))
    assert max(p[2] for p in riser['coping'].positions) == 4.1
    assert len(riser['vent']) > 0
    row = roof_unit_row(dict(w_m=6, d_m=1.5, h_m=1.1, units=5))
    assert len(row['grille']) == 5 * 10
    pieces = roof_service_frame(dict(w_m=2.8, d_m=2.8, h_m=3.2))
    assert max(p[2] for p in pieces['frame'].positions) == 3.2
    assert all(not (abs(x) < 1 and abs(y) < 1) for x, y, _ in pieces['frame'].positions)


def test_parapet_coping_follows_outer_and_court_edges_without_bridging():
    roof = Polygon(box(-12,-12,12,12).exterior.coords, [box(-5,-5,5,5).exterior.coords])
    out = Built('test')
    fit_parapet_cap(out, roof, 18., .5, 'tile-warm-grey',
                    {'material': 'stone-dark-grey', 'lip_m': .05, 'height_m': .12})
    part = out.unique['stone-dark-grey']
    triangles = np.array(part.positions).reshape((-1,3,3))
    assert math.isclose(triangles[:,:,2].max(), 18.62)
    horizontal = triangles[np.all(np.isclose(triangles[:,:,2],18.62),axis=1)]
    polys = [Polygon(t[:,:2]) for t in horizontal]
    area = sum(p.area for p in polys)
    assert 30 < area < 65
    assert all(not p.intersects(box(-4,-4,4,4)) for p in polys)
    assert any(p.intersection(box(-5.2,-5.2,5.2,5.2)).area > 0 for p in polys)


def test_court_bed_is_exactly_the_landscaper_candidate_and_walk_is_separate():
    building = Polygon(box(-20,-20,20,20).exterior.coords, [box(-10,-8,10,8).exterior.coords])
    profile = {'inset_m': 2.75, 'min_area_m2': 50}
    materials = {'layers': {'greens': 'grass', 'surfaces': 'paving-grey'}}
    by_material = {m:p for m,p,z in courtyard_surfaces([('bldg',building,profile)], materials)}
    assert by_material['grass'].equals(next(court_polygons(building,profile)))
    assert by_material['paving-grey'].intersection(by_material['grass']).area == 0.
    assert math.isclose(by_material['paving-grey'].area + by_material['grass'].area, 320.)
    assert not list(courtyard_surfaces([('no courtyard',box(0,0,10,10),profile)],materials))

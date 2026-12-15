"""Architectural checks for the mapped waterfront plinth and the two open roofs."""
import json
from pathlib import Path

from shapely.geometry import Point, shape

from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.building import Built
from twinview_compile.landmarks import colonnade


ROOT = Path(__file__).resolve().parents[1]


def round_forms():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    fn = ROOT / 'map' / 'layers' / 'building_forms.geojson'
    forms = {f['properties']['id'].split('/')[-1]:
             (project_local(shape(f['geometry']), origin), f['properties']['base'], f['properties']['top'])
             for f in json.loads(fn.read_bytes())['features']
             if f['properties']['building'] == '仙林/圆楼'}
    lake = next(project_local(shape(f['geometry']), origin) for f in layers['waters']
                if f['properties']['id'] == '仙林/waters/001')
    return forms, lake


def test_waterside_landing_and_setbacks_follow_the_mapped_bank():
    forms, lake = round_forms()
    platform, foot, coping = forms['湖侧台基']
    assert (foot, coping) == (-.50, .52)
    deck, soffit, finish = forms['临湖悬挑平台']
    assert (soffit, finish) == (.52, .82)
    assert deck.is_valid and deck.geom_type == 'Polygon'
    assert 1.0 < deck.intersection(lake).area < 5.0
    assert deck.difference(platform.buffer(.91)).area < .1
    assert platform.difference(deck.buffer(.03)).area < .6
    assert Point(139.,-718.).distance(deck) < 1.5
    # Seven-decimal WGS84 rounding along a coincident shore is not a new pier.
    assert platform.intersection(lake).area < .2
    lobby, middle, gallery = (forms[k][0] for k in ('入口层', '80', '环廊层'))
    assert lobby.difference(middle.buffer(.02)).area < .01
    assert middle.difference(gallery.buffer(.02)).area < .01
    assert lobby.area < middle.area < gallery.area
    assert gallery.area / lobby.area < 1.2


def test_portico_is_open_beneath_real_slabs_and_the_screen_has_a_recess():
    forms, _ = round_forms()
    assert forms['临湖敞廊板'][1:] == (12.65, 13.29)
    assert forms['高层敞廊板'][1:] == (20.34, 20.81)
    point = Point(137., -718.)
    assert forms['临湖敞廊板'][0].contains(point)
    assert not forms['临湖敞廊板'][0].covers(Point(140., -718.))
    assert not any(poly.contains(point) and base < 7 < top for poly, base, top in forms.values())
    terrace = forms['屋面检修台'][0].representative_point()
    assert forms['屋面检修台'][2] < forms['82'][2] - 1
    assert not forms['82'][0].contains(terrace)
    assert not forms['87'][0].contains(terrace)


def test_mapped_slab_is_not_extruded_again_by_the_column_rule():
    forms, _ = round_forms()
    grammar = json.loads((ROOT/'twin/buildings/圆楼.json').read_bytes())
    feature = next(f for f in grammar['features'] if f.get('slab_interval_m') == [12.65,13.29])
    out = Built('仙林/圆楼')
    colonnade(out, feature, forms.values())
    assert 'concrete-light' not in out.unique  # the slab is already in building_forms
    assert min(z for _,_,z in out.unique['alu-grey'].positions) == .82
    assert max(z for _,_,z in out.unique['alu-grey'].positions) > 13.29

    # The mapped plate must also work with the gate's square-post detailing
    # without an independently authored span.
    square = {**feature, 'square_post_m': 1.2, 'support_inset_m': 1.42}
    detailed = Built('仙林/圆楼')
    colonnade(detailed, square, forms.values())
    assert 'tile-warm-grey' in detailed.unique


def test_east_service_wall_rests_on_gallery_and_does_not_create_a_new_penthouse():
    forms, _ = round_forms()
    wall, base, top = forms['上廊东端实墙']
    roof, soffit, _ = forms['高层敞廊板']
    gallery, _, deck_z = forms['环廊层']
    assert abs(base-deck_z) < .01 and abs(top-soffit) < .01
    assert roof.buffer(.025).covers(wall) and gallery.buffer(.025).covers(wall)
    assert forms['87'][2] == 23.5


def test_depth_stations_keep_the_east_portico_permeable():
    import pytest
    forms, _ = round_forms()
    f = json.loads((ROOT/'twin/buildings/圆楼.json').read_bytes())['features'][2]
    assert len(f['support_stations_m']) == 3 and len(f['support_cross_stations_m']) == 4
    assert all(b-a > 3 for a, b in zip(f['support_cross_stations_m'], f['support_cross_stations_m'][1:]))
    with pytest.raises(ValueError, match='under the slab'):
        colonnade(Built('仙林/圆楼'), {**f, 'support_cross_stations_m': [-100, 100]}, forms.values())


def test_east_portico_shafts_have_full_seating_on_masonry():
    import math
    from itertools import product
    from shapely.geometry import Polygon

    forms, _ = round_forms()
    f = json.loads((ROOT/'twin/buildings/圆楼.json').read_bytes())['features'][2]
    west, south, _, north = forms['81'][0].bounds
    origin = (west, (south + north) / 2)
    phi = math.radians(f['heading_deg'])
    c, s = math.cos(phi), math.sin(phi)
    def p(u, v):
        return origin[0] + c*u-s*v, origin[1] + s*u+c*v
    roof = forms['临湖敞廊板'][0].buffer(.015)
    support = forms['湖侧台基'][0].buffer(.015)
    assert len(f['support_stations_m']) * len(f['support_cross_stations_m']) == 12
    for u, v in product(f['support_stations_m'], f['support_cross_stations_m']):
        w, h = (q/2 for q in f['rectangular_post_m'])
        shaft = Polygon([p(u-w,v-h),p(u+w,v-h),p(u+w,v+h),p(u-w,v+h)])
        assert support.covers(shaft)
        assert roof.covers(shaft)
    assert f['support_base_m'] == forms['临湖悬挑平台'][2]


def test_optional_id_pass_labels_exactly_the_separate_gate_and_apron():
    grammar = json.loads((ROOT/'twin/buildings/圆楼.json').read_bytes())
    assert grammar['features'][0]['observation_part'] == 'south-gate'
    assert all('observation_part' not in f for f in grammar['features'][1:])
    assert len(grammar['observation_parts']['external-apron']) == 6
    assert 'form/仙林/圆楼/临湖悬挑平台' in grammar['observation_parts']['external-apron']
    out = Built('仙林/圆楼')
    assert out.part('paint-grey').material == 'paint-grey'
    out.observation_part = 'south-gate'
    assert out.part('paint-grey').material == 'paint-grey@south-gate'

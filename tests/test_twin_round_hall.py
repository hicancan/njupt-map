"""Architectural checks for the mapped waterfront plinth and the two open roofs."""
import json
from pathlib import Path

from shapely.geometry import Point, shape

from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.building import Built
from src.twin.landmarks import colonnade


ROOT = Path(__file__).resolve().parents[1]


def round_forms():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    fn = ROOT / 'map' / 'layers' / 'building_forms.geojson'
    forms = {f['properties']['id'].split('/')[-1]:
             (_local(shape(f['geometry']), origin), f['properties']['base'], f['properties']['top'])
             for f in json.loads(fn.read_bytes())['features']
             if f['properties']['building'] == '仙林/圆楼'}
    lake = next(_local(shape(f['geometry']), origin) for f in layers['waters']
                if f['properties']['id'] == '仙林/waters/001')
    return forms, lake


def test_waterside_landing_and_setbacks_follow_the_mapped_bank():
    forms, lake = round_forms()
    platform, foot, coping = forms['湖侧台基']
    assert (foot, coping) == (-.50, .82)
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
    point = Point(139., -718.)
    assert forms['临湖敞廊板'][0].contains(point)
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

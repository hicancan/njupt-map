"""The public south gate has a single mapped roof and two rows of free-standing shafts."""
import json
from pathlib import Path

from shapely import union_all
from shapely.geometry import shape

from src.map.authored import project_local, load_layers, origin_of
from twinview_compile.building import Built
from twinview_compile.landmarks import colonnade
from twinview_compile.lettering import load

ROOT = Path(__file__).resolve().parents[1]
ZONE = '仙林/圆楼'
PREFIX = f'form/{ZONE}/南门'


def read(path):
    return json.loads((ROOT / path).read_bytes())


def model():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    grammar = read('twin/buildings/圆楼.json')
    features = [f for f in read('map/layers/building_forms.geojson')['features']
                if f['properties']['building'] == ZONE]
    forms = {}
    for f in features:
        p = f['properties']
        forms[p['id']] = (project_local(shape(f['geometry']), origin), p['base'], p['top'])
    return layers, origin, grammar, forms


def test_gate_forms_share_one_footprint_at_both_levels_of_detail():
    _, _, grammar, forms = model()
    slab, bottom, top = forms[PREFIX + '门廊板']
    shafts, ground, capitals_z = forms[PREFIX + '方柱']
    capitals, lo, hi = forms[PREFIX + '柱头']
    assert bottom == hi and ground == 0 and lo == capitals_z < hi < top
    assert len(shafts.geoms) == len(capitals.geoms) == 8
    assert not shafts.is_empty and shafts.is_valid and capitals.is_valid
    assert 818 < slab.area < 820  # 63 x 13 m before 7-decimal WGS84 rounding.
    assert capitals.covers(shafts) and slab.covers(capitals)
    assert all(1.42 < p.area < 1.46 for p in shafts.geoms)
    assert all(2.04 < p.area < 2.11 for p in capitals.geoms)
    assert all(any(p.centroid.distance(q.centroid) < .012 for q in capitals.geoms)
               for p in shafts.geoms)

    gate = next(f for f in grammar['features'] if f.get('observation_part') == 'south-gate')
    assert [bottom, top] == gate['slab_interval_m'] and gate['support_stations_m'] == []
    assert {'span_m', 'slab_m', 'soffit_m', 'width_m'}.isdisjoint(gate)
    assert set(grammar['observation_parts']['south-gate']) == {
        PREFIX + a for a in ('门廊板', '方柱', '柱头')}
    assert all(any(f['interval_m'] == [b, t] for f in grammar['mass_finishes'])
               for _, b, t in (forms[k] for k in grammar['observation_parts']['south-gate']))

    # Mesh-producing feature must retain roof and lettering without synthesizing a second
    # shell or shaft. Common trim may touch the roof but never descends to street level.
    signs = load(ROOT/'twin/vocabulary/glyphs', read('twin/vocabulary/materials.json'))
    solids = [(part, b, t) for poly, b, t in forms.values()
              for part in getattr(poly, 'geoms', [poly])]
    trim = Built(ZONE)
    colonnade(trim, gate, solids, signs)
    assert 'concrete-light' not in trim.unique
    assert trim.unique['tile-warm-grey'].positions == []
    assert min(z for p in trim.unique.values() for _, _, z in p.positions) >= bottom


def test_west_avenue_remains_open_beneath_the_shared_roof():
    layers, origin, _, forms = model()
    slab, sill, _ = forms[PREFIX+'门廊板']
    shafts, _, _ = forms[PREFIX+'方柱']
    ways = {f['properties']['id']: project_local(shape(f['geometry']), origin)
            for f in layers['ways'] if f['properties'].get('name') == '鼎新大道'}
    center = ways['仙林/way/0536'].intersection(slab)
    assert 12.95 < center.length < 13.05
    assert shafts.distance(center) > 2.1
    low = union_all([g for g, b, t in forms.values() if b <= 1.8 <= t])
    assert low.distance(center) > 2.1
    assert not any(g.intersects(center) for g,b,t in forms.values() if b < sill and t > 1.8)

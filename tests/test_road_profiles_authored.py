"""The road vocabulary classifies geometry; it must not invent cartographic edges."""
import json
from pathlib import Path
from math import isfinite
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]


def test_author_profile_covers_all_mapped_kinds_and_omits_navigation_only_edges():
    rules = json.loads((ROOT/'twin/landscape/ground.json').read_bytes())['ways']
    ways = json.loads((ROOT/'map/layers/ways.geojson').read_bytes())['features']
    present = Counter(f['properties']['kind'] for f in ways)
    assert not present.keys() - rules.keys()
    for kind in ('entrance','access_connector','crossing'):
        assert rules[kind] is None
    for kind, rule in rules.items():
        if not rule:
            continue
        assert rule['family'] in ('carriageway','walkway')
        assert isfinite(rule['width_m']) and rule['width_m'] > 0
        assert isinstance(rule['priority'], int)
        assert 0 <= rule['crossfall'] <= .12
    assert rules['steps']['crossfall'] == 0
    assert rules['footway']['family'] == rules['pedestrian']['family'] == 'walkway'


def test_bound_observations_and_license_are_available_offline():
    doc = json.loads((ROOT/'bindings/roads/source.json').read_bytes())
    assert all((ROOT/path).is_file() for path in doc['inputs'])
    osm = json.loads((ROOT/doc['inputs'][1]).read_bytes())
    assert 'openstreetmap' in osm['osm3s']['copyright'].lower()
    assert osm['osm3s']['timestamp_osm_base']
    assert 'ODbL' in doc['license']

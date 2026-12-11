"""Both consumers must use the authored round outlines and silver faces."""
from collections import defaultdict
import json

import numpy as np
from shapely.geometry import shape
from twinview_compile import building, lettering

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.storey_levels import storey_layout
from src.world.landmarks import building_subjects


def test_south_gate_shafts_share_round_outline_and_silver_faces():
    owner = '仙林/圆楼'
    shaft_id = f'form/{owner}/南门方柱'  # stable legacy map ID
    layers = load_layers(ROOT, names=('campuses', 'buildings', 'building_forms'))
    origin = origin_of(layers)

    def local(geometry):
        return project_local(geometry, origin)

    forms = defaultdict(list)
    for f in layers['building_forms']:
        p = f['properties']
        if p['building'] == owner:
            g = local(shape(f['geometry']))
            forms[p['id']].extend((poly, p['base'], p['top']) for poly in getattr(g, 'geoms', (g,)))
    shafts = forms[shaft_id]
    assert len(shafts) == 8
    roof, _, _ = forms[f'form/{owner}/南门门廊板'][0]
    for poly, low, high in shafts:
        assert (low, high) == (0, 12.88)
        assert len(poly.exterior.coords) == 25
        assert poly.is_valid and 1.10 < poly.area < 1.14
        assert roof.covers(poly)
        radii = np.linalg.norm(np.asarray(poly.exterior.coords[:-1]) - [poly.centroid.x, poly.centroid.y],
                               axis=1)
        assert np.all(np.abs(radii - .6) < .012)
    spec = json.loads((ROOT / 'twin/buildings/圆楼.json').read_bytes())
    assert [k for k, vals in forms.items()
            if any((building.volume_finish(spec, low, high) or {}).get('wall') == 'alu-grey'
                   for _, low, high in vals)] == [shaft_id]
    vocabulary = {k: json.loads((ROOT / f'twin/vocabulary/{k}.json').read_bytes())
                  for k in ('materials', 'components')}
    signs = lettering.load(ROOT/'twin/vocabulary/glyphs', vocabulary['materials'])
    record = next(f['properties'] for f in layers['buildings'] if f['properties']['id'] == owner)

    def storeys(grammar, levels, top, *, authored=None):
        return storey_layout(levels, top, authored=authored, profile=grammar.get('storeys'))

    twin = building.build(spec, record, [row for group in forms.values() for row in group], {}, [],
                          vocabulary | {'glyphs': signs}, forms, storey_resolver=storeys)
    world = next(s for s in building_subjects(ROOT, layers, local, vocabulary)
                 if s.name == 'colonnade/仙林/圆楼/0')

    def shafts_silver(rows):
        faces = np.asarray(next(v for k, v in rows if k == 'alu-grey')).reshape((-1, 3, 3))
        up = np.sort(faces[:, :, 2], axis=1)
        return {tuple(sorted(tuple(np.round(x, 6)) for x in tri))
                for tri in faces[(up[:, 0] == 0) & np.isclose(up[:, -1], 12.88)]}

    expected = shafts_silver(world.surfaces)
    assert len(expected) == 8 * 24 * 2
    assert shafts_silver((k, p.positions) for k, p in twin.unique.items()) == expected
    assert shafts_silver((k, p.positions) for k, p in twin.coarse.items()) == expected

"""Teaching 3's two north-wing roof enclosures, in public map / compiler space."""
import json
import math
import unittest
from functools import lru_cache

from shapely import affinity
from shapely.geometry import Point, box, shape
from twinview_compile.building import Built, anchored_roof_equipment

from src.map.authored import ROOT, _local, load_layers, origin_of


@lru_cache
def exterior():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    to_local = lambda feature: _local(shape(feature['geometry']), origin)
    forms = json.loads((ROOT / 'map/layers/building_forms.geojson').read_text())['features']
    indexed = {f['properties']['id']: f for f in forms}
    masses = [(to_local(indexed[f'form/仙林/教3/{key}']), 0,
               indexed[f'form/仙林/教3/{key}']['properties']['top']) for key in (182, 183)]
    grammar = json.loads((ROOT / 'twin/buildings/教3.json').read_text())
    vocabulary = {'components': json.loads((ROOT / 'twin/vocabulary/components.json').read_text())}
    building = next(f['properties'] for f in layers['buildings'] if f['properties']['id'] == grammar['id'])
    cores = {f['properties']['id']: to_local(f) for f in layers['cores']
             if f['properties'].get('parent') == '仙林/教3/5' and f['properties'].get('kind') == 'stairs'}
    built = Built(grammar['id'])
    anchored_roof_equipment(built, grammar, masses, vocabulary)
    return masses, building, cores, built.placements


class TeachingThreeExterior(unittest.TestCase):
    def test_low_roof_has_both_stair_enclosures_on_real_support(self):
        masses, building, cores, placements = exterior()
        low_top = masses[0][2]
        heads = sorted((p for p in placements if p.component == 'roof-headhouse'
                        and math.isclose(p.z, low_top)), key=lambda p: p.x)
        self.assertEqual(len(heads), 2)
        for pl, name, bound in zip(heads, ('仙林/教3/5/楼梯5', '仙林/教3/5/楼梯6'),
                                   (0.02, 3.05), strict=True):
            core = cores[name]
            pos = Point(pl.x, pl.y)
            self.assertLess(pos.distance(core.minimum_rotated_rectangle.centroid), bound)
            # Horizontal dimensions come from the core below, not an arbitrary copy of the opposite wing.
            self.assertAlmostEqual(pl.params['w_m'] * pl.params['d_m'],
                                   core.minimum_rotated_rectangle.area, delta=.1)
            self.assertAlmostEqual(pl.params['h_m'], building['storey_heights_m'][-1], places=2)
            self.assertAlmostEqual(pl.z + pl.params['h_m'], masses[1][2], places=2)
            self.assertGreater(pl.params['w_m'], pl.params['d_m'])
            self.assertAlmostEqual(math.degrees(pl.yaw), 1.90, places=2)

    def test_keep_each_shift_to_the_roof_support_boundary(self):
        masses, _, cores, placements = exterior()
        roof = masses[0][0]
        heads = sorted((p for p in placements if p.component == 'roof-headhouse'
                        and math.isclose(p.z, masses[0][2])), key=lambda p: p.x)
        for pl, key in zip(heads, (5, 6), strict=True):
            core = cores[f'仙林/教3/5/楼梯{key}'].minimum_rotated_rectangle
            w, d = pl.params['w_m'], pl.params['d_m']
            box0 = affinity.rotate(box(-w/2, -d/2, w/2, d/2), pl.yaw, use_radians=True)
            footprint = affinity.translate(box0, pl.x, pl.y)
            self.assertTrue(roof.covers(footprint))
            self.assertLess(footprint.intersection(masses[1][0]).area, 1e-6)
            dx, dy = core.centroid.x-pl.x, core.centroid.y-pl.y
            shift = math.hypot(dx, dy)
            # Snap to the mapped centre unless the detailed courtyard clips this footprint.
            # Even two centimetres toward the core must put a shifted enclosure off its roof.
            if shift > .02:
                toward = affinity.translate(footprint, dx*.02/shift, dy*.02/shift)
                self.assertFalse(roof.covers(toward))


if __name__ == '__main__':
    unittest.main()

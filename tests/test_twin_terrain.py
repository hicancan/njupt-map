"""Terrain contracts: continuous grade, water level, foundations, and source-free data."""
import json
from pathlib import Path
import unittest

import numpy as np
from shapely.geometry import box, shape

from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.ground import level_waters, tiles
from src.twin.mesh import Part
from src.twin.terrain import Terrain, Water

ROOT = Path(__file__).resolve().parents[1]


class TerrainTests(unittest.TestCase):
    def test_edge_consistency_between_256m_tiles(self):
        model = Terrain({(230.,0.):1.,(280.,0.):5.,(230.,30.):3.,
                         (280.,30.):12.,(256.,11.):7.})
        sample = box(235,3,272,26)
        result = tiles([('paving-grey',sample,.08)],sample.bounds,terrain=model)
        self.assertEqual(set(result),{(0,0),(1,0)})
        seams = []
        for parts in result.values():
            verts, normals, _, _ = parts['paving-grey'].arrays()
            np.testing.assert_allclose([model.ground(x,y)+.08 for x,y,_ in verts],verts[:,2],atol=1e-7)
            mask = np.isclose(verts[:,0],256.)
            self.assertGreater(mask.sum(),1)
            seams.append({tuple(np.round(v,7)):np.round(n,7).tolist() for v,n in zip(verts[mask],normals[mask])})
        self.assertEqual(seams[0],seams[1])

    def test_interior_minimum_supports_foundation(self):
        model = Terrain({(0.,0.):3.,(14.,0.):6.,(0.,14.):9.,(14.,14.):7.,(7.,7.):-3.5})
        foot = box(2,2,12,12)
        lo,hi = model.grade_range(foot)
        self.assertEqual(lo,-3.5)
        self.assertGreater(hi,0.)
        self.assertTrue(all(model.ground(*p)>lo for p in foot.exterior.coords))
        skirt = Part('stone-dark-grey')
        model.foundation(skirt,foot,lo)
        verts, _, _, _ = skirt.arrays()
        self.assertTrue(np.isfinite(verts).all())
        self.assertEqual(float(verts[:,2].min()),0.)
        self.assertGreater(verts[:,2].max(),hi-lo)
        top_cap = verts[verts[:,2]>0.]
        self.assertGreater(len(top_cap),5)
        for x,y,z in top_cap:
            self.assertAlmostEqual(z,max(model.ground(x,y)-lo,0.)+.28,places=6)

    def test_retaining_edge_tops_follow_grade_but_water_is_level(self):
        terrain = Terrain({(0.,0.):3.,(30.,0.):4.,(30.,30.):12.,(0.,30.):6.,(13.,12.):5.})
        lake = box(8.,8.,21.,19.)
        terrain.set_water([Water(lake,-1.5)])
        spec = {'wall_material':'shore-masonry','water_material':'water','bank_z_m':.08}
        parts = tiles([('grass',box(4.,4.,26.,26.),0.)], (4,4,26,26), terrain=terrain,
                      water=[(terrain.waters[0],spec)])[0,0]
        self.assertEqual({p[2] for p in parts['water'].positions},{-1.5})
        toes,tops = 0,0
        for x,y,z in parts['shore-masonry'].positions:
            if abs(z+1.5) < 1e-7:
                toes += 1
            else:
                self.assertAlmostEqual(z,terrain.ground(x,y)+.08,places=7)
                tops += 1
        self.assertGreater(toes*tops,0)
        self.assertEqual(terrain.height(12.,12.),-1.5)
        self.assertAlmostEqual(terrain.height(8.,12.),terrain.ground(8.,12.))
        self.assertGreater(terrain.height(2.,3.),0.)

    def test_published_datum_levels_and_canonical_point_layer(self):
        path = ROOT/'map/layers/terrain.geojson'
        layer = json.loads(path.read_bytes())
        features = layer['features']
        self.assertEqual([f['properties']['id'] for f in features],
                         sorted(f['properties']['id'] for f in features))
        for f in features:
            xy = f['geometry']['coordinates']
            self.assertEqual([round(v,7) for v in xy],xy)
            self.assertEqual(f['properties']['height_m']*2,round(f['properties']['height_m']*2))
            self.assertNotIn('source',f['properties'])
        layers = load_layers(ROOT)
        origin = origin_of(layers)
        local = lambda g:_local(g,origin)
        model = Terrain.load(path, local)
        self.assertAlmostEqual(model.ground(0.,0.),0.,places=8)
        self.assertEqual(model.datum['crs'],'EPSG:3855')
        self.assertEqual(model.datum['origin_m'],33.5)
        self.assertEqual(Terrain.load(path.with_name('missing.geojson'),local).ground(0.,0.),0.)
        campus = local(shape(layers['campuses'][0]['geometry']))
        entries = level_waters(layers,local,{'lake_relief':{}},model,campus.buffer(250.))
        model.set_water([w for w,_ in entries])
        xy,expect = model.water_m['仙林/waters/001']
        self.assertAlmostEqual(model.height(xy.x,xy.y),expect)
        self.assertEqual(expect,-19.5)
        hill = next(f for f in layers['greens'] if f['properties']['id']=='仙林/greens/018')
        lo,hi = model.grade_range(local(shape(hill['geometry'])))
        self.assertGreater(hi-lo,16.)
        self.assertEqual(model.datum['control_resolution_m'],30)


if __name__ == '__main__':
    unittest.main()

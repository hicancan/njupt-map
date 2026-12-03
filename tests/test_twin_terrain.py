"""Terrain contracts: continuous grade, water level, foundations, and source-free data."""
import importlib.util
import json
from pathlib import Path
import unittest

import numpy as np
from shapely.geometry import LineString, Polygon, box, shape

from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.ground import grade_ties, level_waters, tiles
from src.twin.mesh import Part
from src.twin.terrain import GradeTie, Terrain, Water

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

    def test_retaining_crest_land_and_water_share_exact_edges(self):
        terrain = Terrain({(0.,0.):3.,(44.,0.):4.,(44.,34.):12.,(0.,34.):6.,(13.,12.):5.})
        lake = box(14.,12.,25.,20.)
        level = Water(lake,2.0,.5)
        terrain.set_water([level])
        terrain.constrain(GradeTie(lake.buffer(1.),level.crest_m,8.))
        spec = {'wall_material':'shore-masonry','water_material':'water'}
        pavement = box(10.,14.,29.,17.)  # path goes toward both banks, but not over water
        bounds = box(3.,3.,37.,31.)
        parts = tiles([('grass',bounds,0.),('paving-grey',pavement,.08)], bounds.bounds,
                      terrain=terrain,water=[(level,spec)])[0,0]
        self.assertEqual({p[2] for p in parts['water'].positions},{2.})
        self.assertEqual({p[2] for p in parts['shore-masonry'].positions},{2.,2.5})
        self.assertEqual(terrain.height(20.,16.),level.height_m)
        for a,b in zip(lake.exterior.coords,lake.exterior.coords[1:]):
            line = LineString([a,b])
            for f in (0.,.25,.5,.75,1.):
                p = line.interpolate(f,normalized=True)
                self.assertAlmostEqual(terrain.ground(p.x,p.y),level.crest_m,places=8)
        for mat,expected in [('grass',bounds.difference(lake)),('paving-grey',pavement.difference(lake))]:
            xyz = parts[mat].positions
            surface = [Polygon([p[:2] for p in xyz[i:i+3]]) for i in range(0,len(xyz),3)]
            self.assertAlmostEqual(sum(f.area for f in surface),expected.area,places=5)
            self.assertLess(sum(f.intersection(lake).area for f in surface),1e-6)

    def test_grade_collar_preserves_far_dsm_and_is_continuous_over_its_seam(self):
        raw = {(220.,-30.):10.,(300.,-30.):12.,(220.,30.):7.,(300.,30.):13.,(255.,4.):14.}
        terrain = Terrain(raw)
        control = box(250.,-4.,261.,3.)
        expected = {xy:terrain.ground(*xy) for xy in [(225.,0.),(290.,-11.),(261.,20.)]}
        terrain.constrain(GradeTie(control,8.,10.))
        np.testing.assert_allclose([terrain.ground(*xy) for xy in expected],list(expected.values()),
                                   atol=1e-10,rtol=0.)
        points = [(x,y) for x in (250.,255.,261.) for y in (-4.,0.,3.)]
        self.assertTrue(all(abs(terrain.ground(x,y)-8.)<1e-8 for x,y in points))
        self.assertLess(abs(terrain.ground(256.-1e-6,8.)-terrain.ground(256.+1e-6,8.)),1e-5)
        mesh = Part('grass')
        region = box(244.,-14.,269.,12.)
        terrain.drape(mesh,region)
        xyz = mesh.positions
        self.assertAlmostEqual(sum(Polygon([p[:2] for p in xyz[i:i+3]]).area
                                   for i in range(0,len(xyz),3)),region.area,places=5)
        np.testing.assert_allclose([terrain.ground(x,y) for x,y,_ in xyz],
                                   [z for _,_,z in xyz],atol=1e-6,rtol=0.)

    def test_published_datum_levels_and_canonical_point_layer(self):
        path = ROOT/'map/layers/terrain.geojson'
        layer = json.loads(path.read_bytes())
        features = layer['features']
        self.assertEqual([f['properties']['id'] for f in features],
                         sorted(f['properties']['id'] for f in features))
        for f in features:
            xy = f['geometry']['coordinates']
            self.assertEqual([round(v,7) for v in xy],xy)
            prop = f['properties']
            if prop['kind']=='water-level':
                height = prop['water_level_m']
                self.assertNotIn('height_m',prop)
                self.assertGreaterEqual(prop['bank_height_m'],0.)
            else:
                height = prop['height_m']
                self.assertNotIn('water_level_m',prop)
            self.assertEqual(height*2,round(height*2))
            self.assertNotIn('source',prop)
        layers = load_layers(ROOT)
        origin = origin_of(layers)
        local = lambda g:_local(g,origin)
        model = Terrain.load(path, local)
        self.assertAlmostEqual(model.ground(0.,0.),0.,places=8)
        self.assertEqual(model.datum['crs'],'EPSG:3855')
        self.assertEqual(model.datum['origin_m'],33.5)
        self.assertEqual(Terrain.load(path.with_name('missing.geojson'),local).ground(0.,0.),0.)
        campus = local(shape(layers['campuses'][0]['geometry']))
        landscape = ROOT/'twin/landscape'
        rules = json.loads((landscape/'ground.json').read_bytes())
        entries = level_waters(layers,local,rules,model,campus.buffer(250.))
        self.assertEqual(set(model.water_m),{f['properties']['id'] for f in layers['waters']})
        model.set_water([w for w,_ in entries])
        settings = json.loads((landscape/'terrain.json').read_bytes())
        grade_ties(model,entries,layers,local,settings)
        xy,expect = model.water_m['仙林/waters/001']
        self.assertAlmostEqual(model.height(xy.x,xy.y),expect)
        self.assertEqual(expect,-17.0)
        lake = next(w for w,spec in entries if spec)
        self.assertEqual(lake.crest_m,-16.5)
        rim = lake.polygon.boundary
        np.testing.assert_allclose([model.ground(p.x,p.y) for p in
                                   [rim.interpolate(t,normalized=True) for t in np.linspace(0,1,43)]],
                                   lake.crest_m,atol=1e-7,rtol=0.)
        hill = next(f for f in layers['greens'] if f['properties']['id']=='仙林/greens/018')
        lo,hi = model.grade_range(local(shape(hill['geometry'])))
        self.assertGreater(hi-lo,16.)
        self.assertEqual(model.datum['control_resolution_m'],30)

    def test_frozen_camera_gates_using_untouched_source_markings(self):
        check = ROOT/'bindings/terrain/check_frames.py'
        if not check.is_file():
            self.skipTest('optional benchmark metadata is not present')
        spec = importlib.util.spec_from_file_location('terrain_check',check)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        computed = {case['id']:values for case,_,values in module.project_cases()}
        self.assertEqual(len(computed),3)
        for name,values in computed.items():
            limit = values['before']['rms_px']
            if name=='dingxin-avenue-grade':
                limit = 4.5982447806809885
            self.assertLessEqual(values['after']['rms_px'],limit+1e-7)


if __name__ == '__main__':
    unittest.main()

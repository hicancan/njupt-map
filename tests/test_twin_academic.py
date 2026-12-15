"""Academic exteriors and independent roof-plane controls, without original footage."""
import json
import math
from pathlib import Path
import unittest

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon, box, shape

from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.academic import duct_bank, facade_panel, glass_hood, mapped_shells, wall_relief
from twinview_compile.building import Built
from twinview_compile.compare import _project, reference_masks
from twinview_compile.gateways import layout, pavilion

ROOT = Path(__file__).resolve().parents[1]
def read(path): return json.loads((ROOT / path).read_bytes())


class AcademicGeometry(unittest.TestCase):
    def test_single_mapped_body_preserves_caps_and_census_exterior(self):
        p=Polygon([(0,0),(12,0),(12,8),(0,8)], [[(2,2),(4,2),(4,4),(2,4)]])
        coarse=box(0,0,11,8)
        source=[(coarse,0.,19.7),(coarse,19.7,20.)]
        unmodified=mapped_shells('example',p,source)
        self.assertIs(unmodified[0][0],p)
        k={'ring':0,'offset_from_original_vertices_m':[[.1,.15]]*4}
        changed,base,top=mapped_shells('example',p,source,k)[0]
        self.assertTrue(changed.exterior.equals_exact(p.exterior,0.))
        self.assertFalse(changed.interiors[0].equals(p.interiors[0]))
        self.assertEqual((base,top),(0.,19.7))
        self.assertEqual(p.interiors[0].coords[0],(2.,2.))
        for wrong in ({**k,'ring':-1},{**k,'ring':1},{**k,'offset_from_original_vertices_m':[[1,2]]},
                      {**k,'offset_from_original_vertices_m':[[20,0]]*4},
                      {**k,'offset_from_original_vertices_m':[[math.inf,0]]*4}):
            with self.assertRaises(ValueError):
                mapped_shells('example',p,source,wrong)
        with self.assertRaises(ValueError):
            mapped_shells('split building',p,source+[(p,10.,16.)])

    def test_photo_derived_hole_predicts_separately_registered_oblique_holdouts(self):
        observation=read('bindings/campus-exterior/materials-courtyard.json')
        grammar=read('twin/buildings/材料科学与工程学院-新大楼.json')
        camera=read('bindings/cameras/'+observation['oblique_camera']+'.json')
        layers=load_layers(ROOT);origin=origin_of(layers)
        feature=next(f for f in layers['buildings'] if f['properties']['id']==grammar['id'])
        poly=project_local(shape(feature['geometry']),origin)
        corrected=mapped_shells(grammar['id'],poly,[(poly,0.,22.3)],grammar['courtyard_override'])[0][0]
        # Fit only the nine real overhead exterior corners, not a single oblique holdout.
        image=np.array(observation['source_exterior_px'],float)
        world=np.array(poly.exterior.coords)[observation['footprint_exterior_indices']]
        center,centroid=image.mean(0),world.mean(0)
        A=[];B=[]
        for (x,y),(u,v) in zip(image-center,world-centroid):
            A.extend(([x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]));B.extend((u,v))
        H=np.r_[np.linalg.lstsq(A,B,rcond=None)[0],1.].reshape((3,3))
        def ground(points):
            q=np.c_[np.asarray(points)-center,np.ones(len(points))]@H.T
            return q[:,:2]/q[:,2,None]+centroid
        rms=lambda v:float(np.sqrt(np.mean(np.square(v))))
        self.assertAlmostEqual(rms(np.linalg.norm(ground(image)-world,axis=1)),observation['external_control_rms_m'],delta=.002)
        predicted=ground(observation['source_atrium_px'])
        corners=np.array(corrected.interiors[0].coords[:-1])
        match=np.linalg.norm(corners[:,None,:]-predicted[None,:,:],axis=2)
        self.assertEqual(len(set(match.argmin(axis=1))),4)
        self.assertLess(match.min(axis=1).max(),.014)  # original clone quantized lat/lon to 1e-7 deg
        all_err=[];court_err=[]
        for p in camera['holdouts']:
            xyz=p['world_m'][:]
            if p['ring_index']==1:
                xy=min(corners,key=lambda a:np.linalg.norm(a-xyz[:2]))
                xyz=[*xy,observation['height_assumption_m']]
            uv,z=_project(camera,[xyz]);self.assertGreater(z[0],0)
            error=np.linalg.norm(uv[0]-p['pixel_xy']);all_err.append(error)
            if p['ring_index']==1:court_err.append(error)
        self.assertEqual((len(camera['controls']),len(all_err),len(court_err)),(8,6,4))
        self.assertAlmostEqual(rms(court_err),observation['mapped_four_court_rms_px'],delta=.014)
        self.assertAlmostEqual(rms(all_err),observation['mapped_all_six_rms_px'],delta=.014)
        self.assertEqual(camera['residual_px'],observation['frozen_oblique_eight_outer_controls_rms_px'])

    def test_gateways_bracket_existing_approaches_not_the_offset_place(self):
        items = read('twin/landscape/gates.json')
        layers = load_layers(ROOT); origin = origin_of(layers)
        local = lambda g: project_local(g, origin)
        places = {f['properties']['id']:local(shape(f['geometry'])) for f in layers['places']}
        ways = {f['properties']['id']:local(shape(f['geometry'])) for f in layers['ways']}
        footprints = [local(shape(f['geometry'])) for f in layers['buildings']]
        evidence = read('bindings/campus-exterior/gate-exteriors.json')
        for item in items:
            with self.subTest(item['place']):
                placements = layout(layers, local, [item])
                route = ways[item['approach_way']]; place = places[item['place']]
                centre = route.interpolate(route.project(place))
                if item['place'] == '仙林/北门':
                    self.assertEqual(len(placements), 1)
                    p = placements[0]
                    np.testing.assert_allclose([p.x, p.y], centre.coords[0])
                    geometry = pavilion(p.params)
                    self.assertEqual(set(geometry), set(read('twin/vocabulary/components.json')[p.component]['materials']))
                    spacing = p.params['pair_spacing_m']
                    for part in geometry.values():
                        verts = part.arrays()[0]
                        self.assertTrue(np.isfinite(verts).all())
                        self.assertTrue((verts[:,0]<0).any() and (verts[:,0]>0).any())
                        self.assertGreater(np.abs(verts[:,0]).min(), spacing/2-p.params['width_m']*.53)
                    shell = geometry['wall'].arrays()[0]
                    high = shell[shell[:,2] > p.params['height_m'],0]
                    self.assertGreater(np.abs(high).min(), spacing/2)
                else:
                    self.assertEqual(len(placements), 2)
                    self.assertEqual([p.component for p in placements], ['pier', 'pier'])
                    self.assertIn('待补照片', next(v['photo_status'] for v in evidence.values()
                                                if v['place']==item['place']))
                    centers = []
                    for p in placements:
                        w, d = p.params['w_m'], p.params['depth_m']
                        post = affinity.translate(affinity.rotate(box(-w/2,0,w/2,d), p.yaw,
                                                                  origin=(0,0),use_radians=True),p.x,p.y)
                        self.assertGreater(post.distance(route), 4.)
                        self.assertFalse(any(post.intersects(fp) for fp in footprints))
                        centers.append(post.centroid.coords[0])
                    np.testing.assert_allclose(np.mean(centers,axis=0),centre.coords[0],atol=1.e-7)
                    self.assertAlmostEqual(math.dist(*centers),item['post_spacing_m'])
        with self.assertRaisesRegex(ValueError, 'repeated'):
            layout(layers, local, items + items[:1])

    def test_group_camera_uses_mapped_corners_and_entirely_separate_check_buildings(self):
        cam = read('bindings/cameras/campus/BV1jD4y1z7Zu-2358.json')
        layers = load_layers(ROOT); origin = origin_of(layers)
        features = {f['properties']['id']: f for f in layers['buildings']}
        left = {p['building'] for p in cam['controls']}
        right = {p['building'] for p in cam['holdouts']}
        self.assertEqual((len(left),len(right),len(cam['controls']),len(cam['holdouts'])),(3,2,12,7))
        self.assertFalse(left & right)
        for name, metric in [('controls','residual_px'),('holdouts','holdout_rms_px')]:
            pts = cam[name]
            for p in pts:
                f = features[p['building']]
                xy = project_local(shape(f['geometry']), origin).exterior.coords[p['vertex_index']]
                z = f['properties']['height_m'] if p['height'] == 'top' else 0.
                np.testing.assert_allclose([*xy,z],p['world_m'],atol=1.e-5,rtol=0)
            pixels, depths = _project(cam,[p['world_m'] for p in pts])
            self.assertTrue((depths>0).all())
            err = np.linalg.norm(pixels-np.array([p['pixel_xy'] for p in pts]),axis=1)
            np.testing.assert_allclose(err,[p['error_px'] for p in pts],atol=.002,rtol=0)
            self.assertAlmostEqual(float(np.sqrt(np.mean(err**2))),cam[metric],delta=.002)
        masks = read('bindings/campus-exterior/college-group-regions.json')['regions']
        all_buildings = set()
        for region in [cam['silhouette'],*masks.values()]:
            all_buildings.update(region['buildings'])
            visible, valid = reference_masks({**cam,'silhouette':region})
            self.assertTrue((visible & valid).any() and (~visible & valid).any())
        self.assertEqual(all_buildings,left | right)

    def test_local_cladding_and_glazed_hood_stay_on_the_selected_wall(self):
        footprint = box(0,0,10,8)
        out = Built('sample')
        spec = {'near_m':[0,-4],'span':[.35,.6],'z_m':[1.5,6.],
                'depth_m':[.12,.35],'material':'stone-dark-grey'}
        wall_relief(out,footprint,spec)
        xyz = out.unique['stone-dark-grey'].arrays()[0]
        np.testing.assert_allclose(xyz.min(axis=0),[3.5,-.35,1.5])
        np.testing.assert_allclose(xyz.max(axis=0),[6.,-.12,6.])
        hood = {'near_m':[0,-4],'along':.5,'w_m':4.,'depth_m':1.9,'soffit_m':3.5}
        glass_hood(out,footprint,hood)
        pts = out.unique['glass-blue'].arrays()[0]
        self.assertEqual(round(pts[:,2].min(),2),3.50)
        self.assertLess(pts[:,1].max(),0)
        with self.assertRaises(ValueError):wall_relief(out,footprint,{**spec,'span':[-.1,.5]})
        with self.assertRaises(ValueError):glass_hood(out,footprint,{**hood,'w_m':20.})

    def test_facade_and_service_rules_reject_invalid_positions(self):
        p=box(-10.,-9.,10.,9.);out=Built('test')
        panel={'near_m':[0.,-9.],'span':[.1,.9],'z_m':[2.,4.],'grid':[1,2],
               'ribs_m':[.24,.21],'frame':'roof-terracotta','subframe':{'material':'paint-grey','mullion_m':.1,'sill_frac':.4}}
        facade_panel(out,p,panel)
        self.assertEqual(set(out.unique),{'roof-terracotta','paint-grey','glass-dark'})
        with self.assertRaises(ValueError):facade_panel(out,p,{**panel,'near_m':[500.,500.]})
        with self.assertRaises(ValueError):facade_panel(out,p,{**panel,'grid':[0,0]})
        bank={'line_uv_m':[[-4,0],[4,0]],'yaw_deg':0.,'half_width_m':2.,'stations':3}
        duct_bank(out,p,12.,bank)
        with self.assertRaises(ValueError):duct_bank(out,p,12.,{**bank,'line_uv_m':[[-40,0],[4,0]]})


if __name__=='__main__':unittest.main()

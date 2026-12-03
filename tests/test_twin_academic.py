"""Academic exteriors and independent roof-plane controls, without original footage."""
import json
import math
from pathlib import Path
import unittest

import numpy as np
from shapely.geometry import Polygon, box, shape

from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.academic import duct_bank, facade_panel, mapped_shells
from src.twin.building import Built
from src.twin.compare import _project
from src.twin.gateways import layout, pavilion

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
        poly=_local(shape(feature['geometry']),origin)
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

    def test_gateway_keeps_unobserved_gates_as_points(self):
        items=read('twin/landscape/gates.json');layers=load_layers(ROOT);o=origin_of(layers)
        placements=layout(layers,lambda g:_local(g,o),items)
        self.assertEqual(len(placements),1);p=placements[0]
        f=next(f for f in layers['places'] if f['properties']['id']=='仙林/北门')
        np.testing.assert_allclose([p.x,p.y],_local(shape(f['geometry']),o).coords[0])
        self.assertEqual({e['place'] for e in items if e.get('model') is None},{'仙林/东门','仙林/西门'})
        geom=pavilion(p.params)
        vocab=read('twin/vocabulary/components.json')[p.component]['materials']
        self.assertEqual(set(geom),set(vocab))
        for part in geom.values():
            verts=part.arrays()[0]
            self.assertTrue(np.isfinite(verts).all())
            self.assertTrue((verts[:,0]<0).any() and (verts[:,0]>0).any())
        with self.assertRaises(ValueError):layout(layers,lambda g:g,items+items[:1])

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

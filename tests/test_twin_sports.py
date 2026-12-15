"""Venue membership, ground-plane registration and hollow hall geometry."""
import json
from collections import Counter
from pathlib import Path
import unittest

import numpy as np
from shapely import union_all
from shapely.geometry import Point, Polygon, box, shape

from src.map.authored import project_local, load_layers
from src.twin.__main__ import origin_of
from twinview_compile.building import Built
from twinview_compile.sports import Frame, Layout, axes, court, layout, tiled_faces
from twinview_compile.sports_halls import new_hall, old_hall
from twinview_compile.compare import _project

ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_bytes())


class SportsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layers=load_layers(ROOT)
        origin=origin_of(cls.layers)
        cls.local=staticmethod(lambda g:project_local(g,origin))
        cls.rules=read('twin/landscape/ground.json')
        cls.layout=layout(cls.layers,cls.local,cls.rules,read('twin/landscape/sports.json'))
        cls.pitches={f['properties']['id']:cls.local(shape(f['geometry'])) for f in cls.layers['sports']}
        cls.forms={}
        for f in read('map/layers/building_forms.geojson')['features']:
            p=f['properties']
            if '体育馆' not in p['building']:continue
            g=cls.local(shape(f['geometry']))
            cls.forms.setdefault(p['building'],{}).setdefault(p['id'],[]).extend(
                (poly,p['base'],p['top']) for poly in getattr(g,'geoms',[g]))

    def test_courts_and_open_stands(self):
        s=self.layout
        self.assertEqual(set(s.public),{f'仙林/sports/{i:03d}' for i in range(1,11)})
        self.assertEqual({k for k,v in s.public.items() if v['type']=='football'},
                         {'仙林/sports/008','仙林/sports/010'})
        counts=Counter()
        for v in s.public.values():counts[v['type']]+=v.get('courts',0)
        self.assertEqual(dict(counts),dict(football=0,basketball=26,tennis=12,volleyball=10,handball=2))
        stands=union_all(s.stands)
        self.assertAlmostEqual(sum(x.area for x in s.stands),stands.area,places=5)
        covered=[p for p in s.items if p.component=='stand-canopy']
        self.assertEqual(len(s.stands),25);self.assertEqual(len(covered),10)
        f=axes(self.pitches['仙林/sports/010'])
        self.assertTrue(all(f.unmap(Point(p.x,p.y)).y>0 for p in covered))
        solids=[self.local(shape(f['geometry'])) for l in ('buildings','waters') for f in self.layers[l]]
        self.assertLess(stands.intersection(union_all(solids+list(self.pitches.values()))).area,1e-5)

    def test_paint_stays_on_parcel_and_tiles(self):
        s=Layout();f=Frame(110,127,.2)
        zone=f.map(Polygon([(-20,-9),(-20,10),(20,10),(17,-10)]))
        court(s,f,'handball',40,20,zone)
        painted=union_all([g for _,g,_ in s.faces]);self.assertLess(painted.difference(zone).area,1e-6)
        groups=tiled_faces(s.faces,128)
        self.assertGreaterEqual(len(groups),2)
        for (i,j),parts in groups.items():
            for part in parts.values():
                for x,y,z in part.positions:
                    self.assertTrue(i*128-1e-6<=x<=(i+1)*128+1e-6 and j*128-1e-6<=y<=(j+1)*128+1e-6)

    def test_actual_pitch_marks_against_unfitted_pixels(self):
        # These seven manually observed pixels were never used for the camera fit.
        # Four penalty-box intersections use regulation dimensions, not surveyed world points.
        camera=read('bindings/cameras/campus/BV1934y1g7zT-201.json')
        fc=axes(self.pitches['仙林/sports/010'])
        anchors=[(0,-34),(0,34),(0,0),(36,20.16),(36,-20.16),(-36,20.16),(-36,-20.16)]
        xyz=np.array([(*fc.xy(*a),.183) for a in anchors])
        paint=union_all([g for m,g,z in self.layout.faces if m=='sport-chalk' and z==.183])
        self.assertTrue(all(paint.distance(Point(*p[:2]))<.001 for p in xyz))
        project,_=_project(camera,xyz); obs=np.array([p['pixel_xy'] for p in camera['holdouts']])
        errors=np.linalg.norm(project-obs,axis=1)
        self.assertLess(np.sqrt(np.mean(errors**2)),6.0);self.assertLess(max(errors),9.0)

    def test_new_gym_two_high_roofs_and_open_middle(self):
        name='新体育馆';key='仙林/'+name; grammar=read('twin/buildings/'+name+'.json')['gym']
        index=self.forms[key];values=[m for v in index.values() for m in v];b=Built(key)
        new_hall(b,grammar,values,index)
        major=[index[grammar[k]][0][0] for k in ('large_form','small_form')]
        between=major[0].centroid.union(major[1].centroid).convex_hull.difference(union_all(major))
        middle=between.interpolate(.5,normalized=True)
        tri=np.array(b.unique['sport-roof-alloy'].positions).reshape(-1,3,3); tri_polys=[]
        for t in tri:
            poly=Polygon(t[:,:2])
            if poly.is_valid and poly.area>.001:tri_polys.append(poly)
        roofs=union_all(tri_polys)
        self.assertGreater(roofs.distance(middle),1.)
        self.assertGreater(len(b.unique['paving-grey']),0)
        for area in major:self.assertGreater(roofs.intersection(area).area/area.area,.88)
        self.assertGreater(len(b.unique['glass-dark']),10)

    def test_old_gym_roof_colored_emblem_and_concave_slot(self):
        name='体育馆(旧馆)';key='仙林/'+name; rule=read('twin/buildings/'+name+'.json')['gym']
        index=self.forms[key];values=[m for v in index.values() for m in v];b=Built(key)
        from twinview_compile.lettering import load as load_signs
        signs = load_signs(ROOT/'twin/vocabulary/glyphs', read('twin/vocabulary/materials.json'))
        old_hall(b,rule,values,signs)
        for m in ['sport-roof-blue','lacquer-vermilion','paint-navy','sport-court-fill','foliage-autumn-gold']:
            self.assertGreater(len(b.unique[m]),0)
        whole=max(values,key=lambda m:m[2]-m[1])[0]
        slot=whole.convex_hull.difference(whole)
        q=max(getattr(slot,'geoms',[slot]),key=lambda p:p.area).representative_point()
        tri=np.array(b.unique['sport-roof-blue'].positions).reshape(-1,3,3)
        self.assertFalse(any(Polygon(t[:,:2]).is_valid and Polygon(t[:,:2]).area>.01 and
                             Polygon(t[:,:2]).contains(q) for t in tri))

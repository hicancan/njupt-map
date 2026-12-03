"""Residence masses, public exterior types, yard exclusion and geometry identity."""
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path
import unittest

from shapely.geometry import box, mapping, Point
from src.twin.residence import build, resolve, balcony, shells, yards

ROOT=Path(__file__).resolve().parents[1]
def read(path): return json.loads(path.read_text())

class ResidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles=read(ROOT/'twin/buildings/_profiles/residences.json')
        cls.data=[g for p in (ROOT/'twin/buildings').glob('*.json') if 'residence_profile' in (g:=read(p))]

    def test_each_mapped_residence_once(self):
        features=read(ROOT/'map/layers/buildings.geojson')['features']
        expected={f['properties']['id'] for f in features if f['properties'].get('category')=='宿舍'}
        authored={g['id'] for g in self.data}
        self.assertEqual((len(self.data),len(authored)),(83,83))
        self.assertEqual(expected,authored)
        self.assertEqual(Counter(g['residence_profile'] for g in self.data),dict(classic=43,court=7,new=6,quiet=21,recess=6))
        for g in self.data:
            self.assertTrue(g['basis']['observations']); self.assertTrue(g['basis']['note'])

    def test_merged_walls_stage_and_cap(self):
        large=box(0,0,39,16); step=box(2,2,8,8)
        slices=shells([(large,0,18),(step,0,21),(large,18,18.3)])
        self.assertEqual([round(p.area,4) for _,_,p in slices],[624.,624.,36.])
        opts=resolve({'r':{'id':'r','residence_profile':'classic'}},self.profiles)['r']
        out=build(opts,{'levels':6},[(large,0,18),(step,0,21),(large,18,18.3)])
        self.assertNotIn('roof-headhouse',[p.component for p in out.placements])
        self.assertNotIn('residence-balcony',[p.component for p in out.placements if p.z<2])
        self.assertTrue(all(p.room is None for p in out.placements))
        self.assertEqual({round(p.z,2) for p in out.placements if p.component=='residence-balcony'},{3.10,6.15,9.20,12.25})

    def test_unlocated_profile_keeps_its_plain_shell(self):
        for name in ['quiet','new','classic']:
            g=resolve({'r':{'id':'r','residence_profile':name}},self.profiles)['r']
            out=build(g,{'levels':5},[(box(0,0,38,16),0,17)])
            self.assertTrue(all(p.room is None for p in out.placements))
            self.assertEqual(any(p.component=='residence-balcony' for p in out.placements),name!='quiet')
            self.assertEqual(any(p.component=='roof-headhouse' for p in out.placements),name=='classic')

    def test_balcony_readable_outside(self):
        parts=balcony({'w_m':3.,'depth_m':1.1,'h_m':2.85,'frame':True,'drying':True})
        p,n,uv,ao=parts['glass'].arrays()
        self.assertTrue((n[:,1]>.999).all())
        self.assertGreater(max(v[1] for v in parts['shell'].positions), max(p[:,1])+.70)
        self.assertEqual(len(parts),3)

    def test_lan_yuan_recess_is_a_geometric_opening(self):
        from src.twin.residence import recessed_wall
        from src.twin.mesh import Part
        from shapely.geometry import Point as Probe, Polygon as Triangle
        plan=box(0,0,40,14)
        p=Part('wall');profile=self.profiles['recess']
        recessed_wall(p,plan,0,18,18,6,0,-1,profile)
        front=[];back=[]
        for i in range(0,len(p.positions),3):
            tri=p.positions[i:i+3]
            if max(v[1] for v in tri)-min(v[1] for v in tri)>1e-8:continue
            patch=Triangle([(x,z) for x,y,z in tri])
            if abs(tri[0][1])<.001: front.append(patch)
            if abs(tri[0][1]-profile['balcony_m']-.045)<.001:back.append(patch)
        sample=Probe(2.,4.35)
        self.assertFalse(any(t.covers(sample) for t in front))
        self.assertTrue(any(t.covers(sample) for t in back))
        self.assertTrue(any(t.covers(Probe(4.,4.35)) for t in front))

    def test_yards_remain_on_mapped_green(self):
        def feat(id,p): return {'properties':{'id':id},'geometry':mapping(p)}
        layers={'buildings':[feat('A',box(4,4,12,12)),feat('B',box(80,80,90,90))],
                'greens':[feat('g',box(0,10,100,100))]}
        (ident,patch,profile),=yards(layers,lambda p:p,[{'id':'yard','buildings':['A'],'reach_m':8,'coverage':.3}])
        self.assertEqual(profile['source'],'residence-yard');self.assertTrue(patch.covers(Point(8,15)))
        self.assertFalse(patch.covers(Point(8,7)));self.assertFalse(patch.covers(Point(80,85)))

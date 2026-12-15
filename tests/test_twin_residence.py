"""Residence masses, public exterior types, yard exclusion and geometry identity."""
import json
from collections import Counter, defaultdict
from itertools import pairwise
from math import cos, sin
from pathlib import Path
import unittest

from shapely import union_all
from shapely.geometry import box, mapping, Point, Polygon, shape
from twinview_compile.residence import build, resolve, balcony, shells, yards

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
        from twinview_compile.residence import recessed_wall
        from twinview_compile.mesh import Part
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

    def test_collectors_have_a_single_upward_slope_and_no_room_emission(self):
        from twinview_compile.components import GENERATORS
        spec=read(ROOT/'twin/vocabulary/components.json')['roof-solar-bank']
        mats=read(ROOT/'twin/vocabulary/materials.json')
        self.assertTrue(all(not mats[k]['emission'] for k in spec['materials'].values()))
        p=spec['defaults']
        parts=GENERATORS[spec['generator']](p)
        vertices,normals,_,_=parts['cells'].arrays()
        self.assertEqual(len(parts['cells']),p['modules']*2)
        self.assertTrue((normals[:,1]>.15).all() and (normals[:,2]>.75).all())
        self.assertGreater(vertices[:,2].max()-vertices[:,2].min(),p['rise_m']*.85)
        self.assertAlmostEqual(min(v[2] for v in parts['metal'].positions),0.)

    def test_ying_finish_is_on_exposed_mapped_surfaces(self):
        from twinview_compile.residence_detail import solar_rows
        from twinview_compile.building import Built
        base,cap=box(0,0,48,16),box(2,0,8,4)
        g=resolve({'r':{'id':'r','residence_profile':'court'}},self.profiles)['r']
        out=build(g,{'levels':6,'group':'樱苑'},[(base,0,18),(cap,0,21)])
        def front(mat,x,z):
            p=out.unique[mat].positions
            tris=(p[i:i+3] for i in range(0,len(p),3))
            return any(Polygon([(vx,vz) for vx,_,vz in vs]).covers(Point(x,z))
                       for vs in tris if all(abs(vy)<1.e-8 for _,vy,_ in vs))
        self.assertTrue(front('stone-dark-grey',5.,5.))
        self.assertTrue(front('paint-navy',5.,5.94))
        self.assertFalse(front('tile-white',5.,5.))
        self.assertTrue(front('tile-white',20.,5.))
        # The same profile without an evidenced residential group stays neutral.
        other=build(g,{'levels':6},[(base,0,18),(cap,0,21)])
        self.assertFalse(any(p.component=='roof-solar-bank' for p in other.placements))
        self.assertNotIn('stone-dark-grey',other.unique)
        # A long narrow roof split by a hole cannot carry banks over the gap.
        spec=self.profiles['court']['group_details'][0]['detail']['solar']
        roof=base.difference(box(18,2,30,14))
        fitted=Built('roof')
        solar_rows(fitted,roof,18.,(0.,-1.),spec)
        self.assertGreater(len(fitted.placements),1)
        for p in fitted.placements:
            w,d=p.params['w_m']/2,p.params['d_m']/2
            self.assertTrue(roof.buffer(-spec['clearance_m']).covers(box(p.x-w,p.y-d,p.x+w,p.y+d)))

    def test_only_one_courtyard_frame_and_its_six_openings_are_open(self):
        from twinview_compile.residence_detail import courtyard_frame
        from twinview_compile.building import Built
        examples=[g for g in self.data if 'courtyard_frame' in g.get('exterior_detail',{})]
        self.assertEqual([g['id'] for g in examples],['仙林/建筑/202'])
        spec=examples[0]['exterior_detail']['courtyard_frame']
        out=Built('sample')
        courtyard_frame(out,[(0,19,box(0,0,50,15))],19,5,(0.,-1.),self.profiles['new'],spec)
        p=out.unique[spec['material']].positions
        face=min(v[1] for v in p)
        self.assertLess(face,-self.profiles['new']['balcony_m'])
        tris=[]
        for i in range(0,len(p),3):
            vs=p[i:i+3]
            if all(abs(y-face)<1.e-8 for _,y,_ in vs):
                tris.append(Polygon([(x,z) for x,_,z in vs]))
        section=union_all(tris)
        self.assertEqual(len(section.interiors),6)
        self.assertGreater(section.bounds[1],6.)
        self.assertLess(section.bounds[3],16.)

    def test_northern_window_brow_and_paired_lan_piers(self):
        shell=box(0,0,48,16)
        gram=resolve({'n':{'id':'n','residence_profile':'classic'},
                      'l':{'id':'l','residence_profile':'recess'}},self.profiles)
        north=build(gram['n'],{'group':'桃苑','levels':6},[(shell,0,19.2)])
        other=build(gram['n'],{'group':'梅苑','levels':6},[(shell,0,19.2)])
        self.assertIn('stone-dark-grey',north.unique)
        self.assertIn('concrete-light',north.unique)
        self.assertNotIn('concrete-light',other.unique)
        self.assertGreater(min(z for _,_,z in north.unique['concrete-light'].positions),18.)
        lan=build(gram['l'],{'group':'兰苑','levels':6},[(shell,0,19.2)])
        from twinview_compile.teaching_components import vent_grid
        # For each front vent, test the entire slat width against that storey's apertures.
        for v in (p for p in lan.placements if p.component=='vent-grid'):
            self.assertLess(v.y,0.)
            width=max(x for x,_,_ in vent_grid(v.params)['recess'].positions)
            bays=[p for p in lan.placements if p.component=='residence-balcony' and 0<v.z-p.z<2.]
            self.assertTrue(all(abs(v.x-p.x)>width+p.params['w_m']/2 for p in bays))

    def test_real_family_scope_and_every_solar_footprint(self):
        from src.twin.__main__ import load_layers, origin_of, project_local
        layers=load_layers(ROOT)
        origin=origin_of(layers)
        records={f['properties']['id']:f['properties'] for f in layers['buildings']}
        grammars=resolve({g['id']:g for g in self.data},self.profiles)
        masses=defaultdict(list)
        for f in read(ROOT/'map/layers/building_forms.geojson')['features']:
            p=f['properties']
            if p['building'] in grammars:
                masses[p['building']].append((project_local(shape(f['geometry']),origin),p['base'],p['top']))
        banks=Counter()
        orange=[]
        for bid,g in grammars.items():
            out=build(g,records[bid],masses[bid])
            self.assertTrue(all(p.room is None for p in out.placements),bid)
            if 'facade-oxide-orange' in out.unique:
                orange.append(bid)
            positions=set()
            occupied=[]
            for p in out.placements:
                key=(p.component,*[round(x,4) for x in (p.x,p.y,p.z,p.yaw)])
                self.assertNotIn(key,positions,bid)
                positions.add(key)
                if p.component!='roof-solar-bank': continue
                self.assertEqual(records[bid]['group'],'樱苑')
                bands=shells(masses[bid])
                # Exact visible slab, subtracting all rising blocks above this elevation.
                roof=union_all([plan for low,top,plan in bands if abs(top-p.z)<.01])
                roof=roof.difference(union_all([plan for low,top,plan in bands if low>=p.z-.01]))
                w,d=p.params['w_m']/2,p.params['d_m']/2
                hull=Polygon([(p.x+x*cos(p.yaw)-y*sin(p.yaw),p.y+x*sin(p.yaw)+y*cos(p.yaw))
                              for x,y in ((-w,-d),(w,-d),(w,d),(-w,d))])
                self.assertTrue(roof.buffer(-.54,join_style=2).covers(hull),bid)
                self.assertFalse(any(hull.intersects(other) for other in occupied),bid)
                occupied.append(hull)
                banks[bid]+=1
            if records[bid].get('group')=='樱苑':
                self.assertIn('stone-dark-grey',out.unique)
                self.assertTrue(any(p.component=='residence-balcony' and p.params['depth_m']>1.25 and
                                    p.params['open_rail'] for p in out.placements))
        self.assertEqual(set(banks),{f'仙林/樱苑{i}栋' for i in range(50,56)})
        self.assertEqual(orange,['仙林/建筑/202'])
        self.assertEqual(grammars['仙林/竹苑13栋']['roof']['material'],'stone-dark-grey')
        self.assertEqual({grammars[f'仙林/竹苑{i}栋']['roof']['material'] for i in (14,15)},{'roof-membrane'})

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import Point, box, mapping

from src.map.authored import ROOT, load_layers
from src.map.place_levels import resolved_place_parents
from src.map.storey_levels import derive_floors, floor_index
from twinview_compile.building import storeys
from twinview_compile.mesh import Part
from twinview_compile.pack import NONE, Instance, Section, load_pack, mesh_from, write
from src.twin.place_anchors import located_places
from src.twin.room_link_audit import coverage


def feat(i, geometry, **properties):
    return {'type':'Feature', 'properties':{'id':i, **properties}, 'geometry':mapping(geometry)}


class StoreyEvidenceTests(unittest.TestCase):
    def test_numbering_and_null_basement(self):
        b=feat('C/Test', box(0,0,10,10), levels=2, basement_levels=1, height_m=8, storey_outline='footprint')
        out={f['properties']['id']:f for f in derive_floors([b])}
        self.assertEqual(set(out), {'C/Test/1','C/Test/2','C/Test/B1'})
        self.assertIsNone(out['C/Test/B1']['geometry'])
        self.assertNotIn('outline_hint',out['C/Test/B1']['properties'])
        self.assertEqual(out['C/Test/2']['properties']['outline_hint'],{'kind':'exterior_projection','geometry_ref':'C/Test'})
        for key in ('0','-1','B0','B2','B01','01','B','٣',None):
            self.assertIsNone(floor_index(key,b['properties']))
        for key,n in [('1',1),('2',2),('B1',-1)]:
            self.assertEqual(floor_index(key,b['properties']),n)
        place=feat('C/PublicShop',Point(3,4),parent='C/Test/B1')
        layers={'buildings':[b],'places':[place]}
        self.assertEqual(resolved_place_parents(layers),{'C/PublicShop':'C/Test/B1'})
        self.assertEqual(located_places(layers,{'C/Test':b},{},{},lambda x:x),[])
        bad=copy.deepcopy(b);bad['properties']['basement_levels']=True
        with self.assertRaises(ValueError):derive_floors([bad])

    def test_old_teaching_five_not_materials_new(self):
        layers=load_layers(ROOT); records={f['properties']['id']:f for f in layers['buildings']}
        provenance=json.loads((ROOT/'bindings/teaching5-storeys.json').read_bytes())['buildings'][0]
        catalog=json.loads((ROOT/'observations/catalog.json').read_bytes())['sources']
        self.assertIn(provenance['source_id'],catalog)
        self.assertIn(provenance['identity_checks'][1]['source_id'],catalog)
        old=records['仙林/教5']; p=old['properties']
        self.assertEqual((p['levels'],p['basement_levels']),(5,1))
        self.assertIn(provenance['identity_checks'][1]['different_building'],records)
        fs=derive_floors([old])
        self.assertNotIn('仙林/教5/6',{q['properties']['id'] for q in fs})
        self.assertEqual(sum('outline_hint' in q['properties'] for q in fs),5)
        # Floor envelopes and tenant room links never fabricate an interior plate or an evacuation path.
        measured={q['properties']['parent'] for q in layers['floor_plates']}
        self.assertNotIn('仙林/教5/B1',measured)
        gram=json.loads((ROOT/'twin/buildings/教5.json').read_bytes())
        model=storeys(gram,p['levels'],21.9)
        self.assertEqual(len(model),5); self.assertAlmostEqual(sum(height for _,height in model),21.9)

    def test_emissive_room_links_include_nonpalette_and_check_building_identity(self):
        part=Part('demo');part.quad((0,0,0),(1,0,0),(1,0,1),(0,0,1),(0,0),(1,0),(1,1),(0,1))
        shared=mesh_from(part,0,palette=True); local=mesh_from(part,0)
        def run(bid):
            inst=[Instance(0,0,0,0,building=0,room=0),Instance(1,0,0,0,building=bid,room=1),
                  Instance(1,1,0,0,building=0,room=NONE)]
            mf=dict(buildings=['C/X','C/Y'],rooms=['C/R1','C/R2'],materials=[dict(emission='room',pattern={'kind':'glass'})])
            with TemporaryDirectory() as directory:
                path=Path(directory)
                write(path,mf,Section([shared]),Section(),[('0_0',(0,0,128,128),[0,1],Section([local],inst),['building'])])
                manifest,blob=load_pack(path)
            return coverage(manifest,blob,{'C/R1':'C/X/1','C/R2':'C/X/2'})
        self.assertEqual(run(0)['rooms_with_lightable_glass'],2)
        self.assertEqual(run(0)['lightable_glass_instances_with_room'],2)
        with self.assertRaisesRegex(ValueError,'parent building'):run(1)

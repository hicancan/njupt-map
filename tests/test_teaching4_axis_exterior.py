import importlib.util
import hashlib
import json
from pathlib import Path
import unittest

from shapely.geometry import shape
from src.map.authored import ROOT, project_local, load_layers, origin_of


def module(file):
    path=ROOT/'bindings/campus-exterior/teach4'/file
    spec=importlib.util.spec_from_file_location(path.stem,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod


class Teaching4Review(unittest.TestCase):
    def test_grammar_does_not_contain_observer_notes(self):
        cfg=json.loads((ROOT/'twin/buildings/教4.json').read_bytes())
        self.assertNotIn('basis',cfg)
        b=json.loads((ROOT/'bindings/campus-exterior/teach4/prior-observations.json').read_bytes())
        self.assertIn('bilibili-BV1PqDQB2Epk@37',b['observations'])
        self.assertIn('inferred',b)
        self.assertEqual(len(cfg['features']),1)
        self.assertEqual(cfg['features'][0]['entrance'],'仙林/教4/entrance/03')

    def test_four_reviewed_camera_records_keep_their_original_pixels(self):
        review=json.loads((ROOT/'bindings/campus-exterior/teach4/review.json').read_bytes())
        frames=review['body']['frames']
        self.assertEqual([f['second'] for f in frames],[31,32,33,34])
        for f in frames:
            p=ROOT/'bindings/cameras'/f"BV1bN41177FV-{f['second']}.json"
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),f['cam_sha256'])

    def test_trial_keeps_support_without_rewriting_rings_or_stairs(self):
        audit=module('check.py');hyp=module('hypotheses.py')
        layers=load_layers(ROOT);o=origin_of(layers);local=lambda f:project_local(shape(f['geometry']),o)
        features=json.loads((ROOT/'map/layers/building_forms.geojson').read_bytes())['features']
        forms={f['properties']['id']:(f['properties'],local(f)) for f in features}
        cores={f['properties']['id']:local(f) for f in layers['cores']}
        cfg,probe=hyp.proposals()
        before=audit.inspect_roofs(cfg,forms,cores)
        houses=[x for x in cfg['roof']['equipment'] if x['c']=='roof-headhouse']
        for h,(k,_,_) in zip(houses,hyp.PROBES,strict=True):h['offset_m']=probe[k]
        trial=audit.inspect_roofs(cfg,forms,cores)
        for a,b in zip(before,trial,strict=True):
            self.assertEqual(a['size_m'],b['size_m'])
            self.assertEqual(a['form'],b['form'])
            self.assertGreaterEqual(b['roof_edge_clearance_m'],.25)
            self.assertLessEqual(b['centre_gap_m'],a['centre_gap_m'])
        self.assertLess(trial[0]['core_fraction'],.02)
        self.assertGreater(trial[1]['core_fraction'],.8)
        self.assertGreater(trial[2]['core_fraction'],.60)

    def test_height_order_and_linked_courtyards(self):
        layers=load_layers(ROOT)
        building=next(f for f in layers['buildings'] if f['properties']['id']=='仙林/教4')
        p=building['properties'];self.assertEqual(len(p['storey_heights_m']),p['levels'])
        self.assertEqual(len(shape(building['geometry']).interiors),2)
        forms=json.loads((ROOT/'map/layers/building_forms.geojson').read_bytes())['features']
        bodies=[f for f in forms if f['properties']['building']=='仙林/教4' and f['properties']['base']==0]
        self.assertEqual(len(bodies),3)
        self.assertAlmostEqual(max(f['properties']['top'] for f in bodies),sum(p['storey_heights_m']))
        self.assertEqual(sorted(len(shape(f['geometry']).interiors) for f in bodies),[0,1,1])

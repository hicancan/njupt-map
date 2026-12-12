"""Prove the isolated basin-wall pack did not change authored campus support."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile

import zstandard

from src.world.format import read_planes


CAMPUS = 'luanti/games/njupt/mods/campus/'
LIFE = 'luanti/games/njupt/mods/campus_life/'


def unpack(path):
    with path.open('rb') as source, zstandard.ZstdDecompressor().stream_reader(source) as raw:
        with tarfile.open(fileobj=raw,mode='r|') as arc:
            return {e.name:arc.extractfile(e).read() for e in arc if e.isfile()}


def audit(before, after):
    old,new=map(unpack,(before,after))
    changed={key for key in old.keys() & new if old[key] != new[key]}
    assert not old.keys()-new.keys()
    assert changed=={CAMPUS+s for s in ('landmarks.json','landmarks.lua','materials.json')},changed
    assert all(k.startswith(CAMPUS+'models/campus_landmark_') or
               k.startswith(CAMPUS+'textures/campus_landmark_palette_') or
               k==CAMPUS+'textures/campus_mat_granite_charcoal_polished.png'
               for k in new.keys()-old.keys())
    previous,current=(json.loads(p[CAMPUS+'materials.json']) for p in (old,new))
    assert current['materials'].pop('granite-charcoal-polished')['kind']=='stone'
    assert previous==current
    meta=json.loads(new[CAMPUS+'campus.json'])
    tags=json.loads(new[LIFE+'tracks.json'])['fingerprint']
    assert all(hashlib.sha1(new[CAMPUS+name]).hexdigest()==value for name,value in tags.items())
    a,b=(json.loads(p[CAMPUS+'landmarks.json']) for p in (old,new))
    assert b['subjects'][:-1]==a['subjects'] and b['solid']==a['solid']
    wall=b['subjects'][-1]
    assert wall['subject']=='仙林/南门/水幕墙'
    assert wall['texture']!='campus_landmark_palette.png'
    assert CAMPUS+'textures/'+wall['texture'] in new
    assert all(CAMPUS+'models/'+part['model']+'.obj' in new for part in wall['parts'])
    occup=b['shaped']
    with tempfile.TemporaryDirectory() as tmp:
        x=Path(tmp)/'campus.bin'
        x.write_bytes(new[CAMPUS+'campus.bin'])
        arrays=read_planes(x,meta['w'],meta['h'])
        for (x,y,z),box in occup:
            j,i=z-meta['z0'],x-meta['x0']
            assert arrays['water'][j,i]==-18 and y>-18
            assert x>=50 and -812<=z<=-807 and arrays['building'][j,i]==0
            assert all(-.5 <= v <= .5 for v in box)
            assert all(box[i]<box[i+3] for i in range(3))
    return {
        'baseline_sha256':hashlib.sha256(before.read_bytes()).hexdigest(),
        'candidate_sha256':hashlib.sha256(after.read_bytes()).hexdigest(),
        'bytes':after.stat().st_size,
        'byte_delta':after.stat().st_size-before.stat().st_size,
        'preserved_mobility_fingerprints':tags,
        'retained_existing_landmarks':len(a['subjects']),
        'parts':len(wall['parts']),
        'triangles':sum(p['triangles'] for p in wall['parts']),
        'above_water_collision_boxes':len(occup),
        'collision_x_bounds':[min(q[0][0] for q in occup),max(q[0][0] for q in occup)],
        'wall_scoped_game_only':True,
    }


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('before','after'):
        p.add_argument(name,type=Path)
    print(json.dumps(audit(**vars(p.parse_args())),indent=2))

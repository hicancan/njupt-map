"""Isolate the visual change from the exact water-only world package."""
import argparse
import hashlib
import json
from pathlib import Path

from audit_basin import CAMPUS, unpack


def audit(before, after):
    a,b=map(unpack,(before,after))
    old,new=(json.loads(x[CAMPUS+'landmarks.json']) for x in (a,b))
    assert old['solid']==new['solid'] and old['shaped']==new['shaped']
    gate='colonnade/仙林/圆楼/0'
    old_parts,new_parts=(next(x for x in q['subjects'] if x['subject']==gate)
                         for q in (old,new))
    assert [s for s in old['subjects'] if s['subject']!=gate] == [
        s for s in new['subjects'] if s['subject']!=gate]
    expected={CAMPUS+'models/'+p['model']+'.obj' for p in old_parts['parts']}
    expected.update(CAMPUS+k for k in ('landmarks.json','landmarks.lua'))
    assert {k for k in a.keys() & b.keys() if a[k]!=b[k]} <= expected
    assert not a.keys()-b.keys() and b.keys()-a.keys() == {CAMPUS+'textures/'+new_parts['texture']}
    tops=json.loads(b[CAMPUS+'finished.json'])
    assert not set(map(tuple,new['covered'])) & {(x,y,z) for x,z,y,_ in tops['columns']}
    assert all((x<44 or x>64) and -728<z<-712 for x,y,z in new['covered'])
    return dict(before_sha256=hashlib.sha256(before.read_bytes()).hexdigest(),
                after_sha256=hashlib.sha256(after.read_bytes()).hexdigest(),
                bytes=after.stat().st_size,delta_bytes=after.stat().st_size-before.stat().st_size,
                existing_shaft_voxels_visually_replaced=len(new['covered']),
                central_route_and_finished_arrays_unchanged=True,
                old_portal_triangles=sum(p['triangles'] for p in old_parts['parts']),
                new_portal_triangles=sum(p['triangles'] for p in new_parts['parts']))


if __name__=='__main__':
    opts=argparse.ArgumentParser(description=__doc__)
    opts.add_argument('before',type=Path)
    opts.add_argument('after',type=Path)
    print(json.dumps(audit(**vars(opts.parse_args())),indent=2))

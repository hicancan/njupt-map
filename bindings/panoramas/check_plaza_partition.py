"""Independent before/after packed columns and explicit map reserve overlap counts."""
import argparse
from pathlib import Path
import json

import numpy as np
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, project_local
from src.world.audit import read_columns, spans


def compare(base, candidate, root):
    old, a = read_columns(base, True)
    new, b = read_columns(candidate, True)
    if old != new or a.keys() != b.keys():
        raise ValueError('different world headers or arrays; do not compare by raw index')
    s = old['surfaces']
    m = a['surf'] != b['surf']
    classes, n = np.unique(a['surf'][m].astype(int)*len(s)+b['surf'][m],return_counts=True)
    counts = {s[c//len(s)]+' -> '+s[c%len(s)]:int(v) for c,v in zip(classes,n,strict=True)}
    x0,z0,w,h = (old[k] for k in ('x0','z0','w','h'))
    conflicts = {}
    for kind, rows in load_layers(root, names=('greens','waters','buildings','sports')).items():
        keep = np.zeros_like(m)
        for r in rows:
            geo = project_local(shape(r['geometry']),old['origin_easting_northing'])
            for row,x1,x2 in spans(geo,(x0,z0,w,h)):
                keep[row,x1:x2] = True
        conflicts[kind] = int((keep & m).sum())
    def sample(planes):
        data = planes['surf'][-760-z0:-720-z0,45-x0:65-x0]
        if data.size != 800:
            raise ValueError('witness outside packed campus')
        return {s[c]:int(n) for c,n in zip(*np.unique(data,return_counts=True))}
    deltas={k:int(np.count_nonzero(a[k] != b[k])) for k in a}
    passed=(not any(conflicts.values()) and not any(v for k,v in deltas.items() if k!='surf')
            and set(counts)<= {'grass -> paving','path -> paving'} and sample(b).get('grass',0)==0)
    return dict(passed=passed,checked_cells=m.size,changes=deltas,transitions=counts,
                reserve_conflicts=conflicts,gate_sample_800={'before':sample(a),'after':sample(b)})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path);parser.add_argument('candidate',type=Path)
    parser.add_argument('--root',type=Path,default=ROOT)
    args=parser.parse_args()
    r=compare(args.base,args.candidate,args.root)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    raise SystemExit(0 if r['passed'] else 1)

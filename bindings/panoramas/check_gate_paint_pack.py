"""Compare the shipped Luanti nodes before/after (not the generator's event counters)."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile

import numpy as np
from shapely.geometry import shape
import zstandard

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.audit import read_columns


def unpack(path):
    files, nodes = {}, None
    with path.open('rb') as fp, zstandard.ZstdDecompressor().stream_reader(fp) as stream:
        with tarfile.open(fileobj=stream, mode='r|') as tar:
            for member in tar:
                if not member.isfile(): continue
                data = tar.extractfile(member).read()
                files[member.name] = hashlib.sha256(data).hexdigest()
                if member.name == 'luanti/games/njupt/mods/campus/facilities.json':
                    obj = json.loads(data)
                    nodes = {(x,y,z): obj['names'][n-1] for tile in obj['tiles'].values()
                             for x,y,z,n in tile}
    if nodes is None: raise ValueError('no facility payload')
    return files, nodes


def audit(before, after, root=ROOT):
    # Independent quarter-cell test: map every new paint bit to its nearest
    # declared stripe in tangent/normal coordinates without importing the mesh generator.
    layers = load_layers(root, names=('campuses','places'))
    crossing, = json.loads((root/'twin/landscape/road-markings.json').read_bytes())['crossings']
    anchor = project_local(shape(next(f['geometry'] for f in layers['places']
                            if f['properties']['id'] == crossing['anchor'])),origin_of(layers))
    start, end = np.array(crossing['ends_m']) + [anchor.x, anchor.y]
    vec = end-start; length = np.linalg.norm(vec); axis = vec/length
    normal = np.array([-axis[1], axis[0]]); stations = np.array(crossing['fraction']) * length
    h, a = read_columns(after, True)
    af, an = unpack(before); bf, bn = unpack(after)
    only_changed = sorted(k for k in af.keys()|bf.keys() if af.get(k)!=bf.get(k))
    changed = {k:n for k,n in bn.items() if an.get(k)!=n}; lost = an.keys()-bn.keys()
    totals = Counter(); outliers = 0; overwritten = 0; unsafe = 0
    for (x,y,z), n in changed.items():
        old = an.get((x,y,z))
        if old is not None or not n.startswith('ink_'):
            overwritten += 1; continue
        j,i = z-h['z0'],x-h['x0']
        if (h['surfaces'][a['surf'][j,i]] != 'asphalt' or a['building'][j,i] or
                y != a['ground'][j,i]+1):
            unsafe += 1
        mask = int(n[4:],16)
        for bit in range(16):
            if not mask & 1<<bit:continue
            rz, rx = divmod(bit,4)
            delta = np.array([x+(rx+.5)/4,z+(rz+.5)/4])-start
            d = abs(delta@axis-stations); idx = int(np.argmin(d))
            if abs(normal@delta)>crossing['span_m']/2+1e-8 or d[idx]>crossing['paint_m']/2+1e-8:
                outliers += 1
            else: totals[idx] += 1
    passed = (only_changed==['luanti/games/njupt/mods/campus/facilities.json'] and not lost and
              not overwritten and not unsafe and not outliers and len(totals)==len(stations))
    return dict(passed=passed, base_pack_sha256=hashlib.sha256(before.read_bytes()).hexdigest(),
                candidate_pack_sha256=hashlib.sha256(after.read_bytes()).hexdigest(),
                file_count=[len(af),len(bf)], changed_files=only_changed,
                new_nodes=len(changed), overwritten_old_nodes=overwritten, removed_nodes=len(lost),
                non_asphalt_building_or_wrong_height=unsafe, outside_paint_subcells=outliers,
                added_quarter_metre_subcells=sum(totals.values()), distinct_stripes=len(totals))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('base',type=Path);p.add_argument('candidate',type=Path)
    args=p.parse_args(); result=audit(args.base,args.candidate)
    print(json.dumps(result,indent=2)); raise SystemExit(not result['passed'])

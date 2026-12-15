"""Reproduce the Teaching 1 entrance and silhouette checks on a compiled pack.

All PNG/JSON files are written to the caller's output directory. No video or
image is required. The optional catalog receipt is for the owner's private use.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import sys

import numpy as np
from PIL import Image
from shapely.geometry import Point, shape
from twinview_compile import building
from twinview_compile.academic import _edge
from twinview_compile.compare import measure, packed_silhouette, reference_masks
from twinview_compile.pack import COARSE, load_pack, read_packed_section

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from src.twin.ground import mapped_terrain

BID = '仙林/教1'


def data(path):
    return json.loads(path.read_bytes())


def entrance_check(layers, loc):
    grammar = data(ROOT / 'twin/buildings/教1.json')
    vocabulary = {'components': data(ROOT / 'twin/vocabulary/components.json')}
    building_record = next(f for f in layers['buildings'] if f['properties']['id'] == BID)
    forms = [(loc(f), f['properties']['base'], f['properties']['top'])
             for f in data(ROOT / 'map/layers/building_forms.geojson')['features']
             if f['properties']['building'] == BID]
    doors = {f['properties']['id']: loc(f) for f in layers['entrances'] if f['properties']['parent'] == BID}
    shell = max((s for s in forms if abs(s[1]) < .01), key=lambda s:s[0].area)[0]
    assert not grammar.get('shell_profile'), 'run the entrance check against its actual shell profile'
    # Return the indexed placements, not material-based pixel guesses. Room IDs
    # do not place the generic facade grid, so no timetable or rooms are read here.
    unreserved = deepcopy(grammar)
    unreserved.get('academic_detail', {}).pop('blank_bays', None)
    before, after = [building.build(g, building_record['properties'], forms, doors, [], vocabulary)
                     for g in (unreserved, grammar)]

    def in_bay(out, anchor):
        # For a facade window, +Y is the outer normal: (-sin yaw, cos yaw).
        # The next tests use the actual selected wall segment and a point-only
        # interpretation of the mapped entrance, not a claimed doorway width.
        a, axis, _ = _edge(shell,[anchor.x-shell.centroid.x,anchor.y-shell.centroid.y], 'outer')
        u = (anchor.x-a[0])*axis[0]+(anchor.y-a[1])*axis[1]
        at = Point(a[0]+u*axis[0],a[1]+u*axis[1])
        overlap = []
        for p in out.placements:
            if p.component != 'window-ribbon' or p.z > 1.5 or p.z+p.params['h_m'] < 1.5:
                continue
            tx,ty = math.cos(p.yaw), math.sin(p.yaw)
            dx,dy = at.x-p.x,at.y-p.y
            if abs(dx*ty-dy*tx) < .03 and abs(dx*tx+dy*ty) <= p.params['w_m']/2:
                overlap.append({'offset_along_window_m':round(abs(dx*tx+dy*ty),4),
                                'width_m':p.params['w_m']})
        return round(anchor.distance(at),4),overlap

    checks = {}
    for key, entrance in sorted(doors.items()):
        projection, overlap_before = in_bay(before, entrance)
        _, overlap_after = in_bay(after, entrance)
        checks[key] = dict(point_to_facade_m=projection,
                           baseline_windows_across_point=overlap_before,
                           current_windows_across_point=overlap_after)
    # Compare placements, not just counts. This ensures no pier, canopy,
    # neighbouring bay, upper storey, gallery or roof piece moved.
    def stamp(p): return (p.component,p.x,p.y,p.z,p.yaw,tuple(sorted(p.params.items())))
    first,last = [Counter(stamp(p) for p in b.placements) for b in (before,after)]
    removed, added = list((first-last).elements()), list((last-first).elements())
    if not (len(removed)==1 and removed[0][0]=='window-ribbon' and not added):
        raise ValueError('expected only one removed window and zero additional or moved placements')
    if not (len(checks)==3 and sum(len(r['baseline_windows_across_point']) for r in checks.values())==1
            and all(not r['current_windows_across_point'] for r in checks.values())):
        raise ValueError('window/registered entrance check failed')
    return checks,{'removed':len(removed),'added':len(added),'unchanged':sum((first&last).values())}


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('--pack', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--private-receipt', action='store_true',
                   help='write source basenames/catalog checksums to private --out; no media copied')
    args = p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    local = lambda geom: project_local(geom,origin)
    loc = lambda f: local(shape(f['geometry']))
    terrain,_ = mapped_terrain(ROOT/'map',layers,local,loc(layers['campuses'][0]).buffer(250.),
                               datum_info=data(ROOT/'twin/landscape/vertical-datum.json'))
    grades = {f['properties']['id']:float(terrain.grade_range(loc(f))[0]) for f in layers['buildings']}
    checks, delta = entrance_check(layers,loc)
    manifest, blob = load_pack(args.pack)
    idx = manifest['buildings'].index(BID)
    own = [c for c in manifest['chunks'] if idx in c['buildings']]
    coarse = read_packed_section(blob,manifest['eager'])
    if not any(r[8]==idx and r[10]&COARSE for r in coarse[3]) or not own:
        raise ValueError('building missing a packed coarse or detailed representation')
    stats = {'pack_sha256':sha256(blob).hexdigest(),
             'bytes':{'manifest':(args.pack/'manifest.json').stat().st_size,'full_world_pack':len(blob),
                      'shared_detailed_ranges_needed_for_building':sum(c['length'] for c in own)},
             'detail_tile_ids':[c['id'] for c in own],'registered_entrances':checks,
             'component_edit':delta, 'frames':{}}
    receipt_ids={'local-jiao-1','bilibili-BV1PqDQB2Epk'}
    for path in sorted((ROOT/'bindings/cameras').glob('*.json')):
        record=data(path)
        if record.get('silhouette',{}).get('buildings')!=[BID]:continue
        receipt_ids.add(record['source']['id'])
        peers=sorted({'/'.join(c['form'].split('/')[1:-1]) for c in record['controls']}-{BID})
        # Leave the target out for the first comparison. Another useful number
        # is the original projection expressed in the target's local Z datum.
        shifts={'other_controls':median(grades[b] for b in peers),'target_local':grades[BID]}
        ref,valid=reference_masks(record); views={}
        for method, dz in shifts.items():
            cam=deepcopy(record);cam['position'][2]+=dz
            render=packed_silhouette(cam,args.pack)
            metrics=measure(render,ref,valid)
            views[method]={'z_shift_m':dz,**metrics}
            if method=='other_controls':
                (args.out/(path.stem+'.camera.json')).write_text(json.dumps(cam,ensure_ascii=False)+'\n',encoding='utf-8')
                # Synthetic overlay: grey outside ROI, navy agreement, cyan
                # reference-only, magenta model-only. No original pixels.
                col=np.empty((*render.shape,3),np.uint8);col[:]=[246,248,250];col[render]=[174,183,196]
                col[(ref|render)&valid]=[55,81,103];col[~ref&render&valid]=[214,83,136]
                col[ref&~render&valid]=[5,160,183]
                Image.fromarray(col).save(args.out/(path.stem+'.residual.png'))
        stats['frames'][path.stem]={'annotation':record['annotation'],'control_buildings_except_target':peers,
                                    'camera_record_sha256':sha256(path.read_bytes()).hexdigest(),'views':views}
    if len(stats['frames']) != 6: raise ValueError('expected six registered Teaching 1 frames')
    (args.out/'audit.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if args.private_receipt:
        catalog=data(ROOT/'observations/catalog.json')['sources']
        receipt=[{'source':k,'filename':Path(catalog[k]['local_path']).name,'sha256':catalog[k]['sha256'],
                  'verification':'existing catalog fingerprint, source media not reread'}
                 for k in sorted(receipt_ids)]
        (args.out/'private-catalog-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()

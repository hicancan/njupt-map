"""Project local terrain edges into frozen camera records. Optional local review figures.

Neither the photo edges nor the DEM participate in an optical refit. The only
camera change is a common Z rebase onto the same map-known reference building.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, shape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.compare import _project
from src.twin.terrain import Terrain


def errors(points, line):
    d = line[1:] - line[:-1]
    dd = np.einsum('ij,ij->i', d, d)
    if not (dd > 0).all():
        raise ValueError('duplicate projected vertex')
    v = points[:,None,:] - line[:-1]
    t = np.clip(np.einsum('mij,ij->mi',v,d)/dd, 0.,1.)
    e = np.linalg.norm(v-t[...,None]*d,axis=-1).min(axis=1)
    return {'mean_px':float(e.mean()), 'rms_px':float(np.sqrt(np.mean(e*e))),
            'p95_px':float(np.percentile(e,95)), 'per_mark_px':e.tolist()}


def project_cases():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    local = lambda f:_local(shape(f['geometry']),origin)
    terrain = Terrain.load(ROOT/'map'/'layers'/'terrain.geojson', lambda g:_local(g,origin))
    buildings = {f['properties']['id']:local(f) for f in layers['buildings']}
    specs = json.loads((HERE/'frame-edges.json').read_bytes())['cases']
    for spec in specs:
        cam = json.loads((ROOT/'bindings'/'cameras'/(spec['camera']+'.json')).read_bytes())
        target = next(local(f) for f in layers[spec['layer']] if f['properties']['id']==spec['target'])
        line = target if target.geom_type == 'LineString' else target.exterior
        lo,hi = spec['vertices_inclusive']
        knots = list(line.coords)[lo:hi+1]
        xy = []
        for a,b in zip(knots,knots[1:]):
            xy.extend(terrain.edge_points(LineString([a,b]))[:-1])
        xy.append(knots[-1])
        xy = list(dict.fromkeys(xy))
        shift = terrain.grade_range(buildings[spec['anchor']])[0]
        after = dict(cam,position=[*cam['position'][:2],cam['position'][2]+shift])
        off = spec['offset_m']
        if spec['kind']=='water':
            z = terrain.water_m[spec['target']][1]
            elevations = [z]*len(xy)
        else:
            elevations = [terrain.ground(x,y)+off for x,y in xy]
        p0, d0 = _project(cam, [[x,y,off] for x,y in xy])
        p1, d1 = _project(after, [[x,y,z] for (x,y), z in zip(xy,elevations,strict=True)])
        if np.min([d0,d1]) <= 0.:
            raise ValueError('unmeasurable projection behind camera')
        refs = np.asarray(spec['observed_px'],float)
        yield spec,p0,p1, {'camera':spec['camera'],'anchor':spec['anchor'],'camera_z_shift_m':round(shift,4),
                           'before':errors(refs,p0),'after':errors(refs,p1),'observations':len(refs)}


def review(original, target, region, before, after, metrics):
    src = Image.open(original).convert('RGB')
    if src.size != (1920,1080):
        raise ValueError('terrain review uses the native 1920 x 1080 reference')
    x,y,X,Y = region['crop']
    w,h = X-x,Y-y
    out = Image.new('RGB',(2*w+12,h+48),'#1a2027')
    d = ImageDraw.Draw(out)
    for i,p in enumerate((before,after)):
        tile = src.crop((x,y,X,Y)); dr=ImageDraw.Draw(tile)
        dr.line([(u-x,v-y) for u,v in p],fill='#ff32a6' if i==0 else '#2cdef0',width=2)
        for u,v in region['observed_px']:
            dr.ellipse((u-x-3,v-y-3,u-x+3,v-y+3),outline='white',width=2)
        ox = i*(w+12)
        out.paste(tile,(ox,36))
        mode = 'Flat reference' if i==0 else 'Ground model'
        rms = metrics['before' if i==0 else 'after']['rms_px']
        d.text((ox+12,12),f'{mode}  ·  white = marked edge  ·  RMS {rms:.1f} px',fill='#faf5dd')
    out.save(target)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--review-dir', type=Path)
    ap.add_argument('--local-frame', type=Path, action='append', help='native frame, in the listed case order')
    args = ap.parse_args()
    if (args.review_dir is None) != (args.local_frame is None):
        ap.error('review output and local frames are required together')
    report = {}
    for i,(case,before,after,metrics) in enumerate(project_cases()):
        report[case['id']] = metrics
        if args.review_dir:
            args.review_dir.mkdir(parents=True,exist_ok=True)
            review(args.local_frame[i],args.review_dir/(case['id']+'.png'),case,before,after,metrics)
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))

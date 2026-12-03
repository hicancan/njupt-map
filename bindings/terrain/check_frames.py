"""Project local terrain edges into frozen camera records. Optional local review figures.

Neither the photo edges nor the DEM participate in an optical refit. The only
camera change is a common Z rebase onto the same map-known reference building.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, shape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.ground import grade_ties, level_waters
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


def published_first(path,local,digest):
    """Read only the preserved, published control layer, regardless of its old field names."""
    source_bytes = path.read_bytes()
    if hashlib.sha256(source_bytes).hexdigest()!=digest:
        raise ValueError('first-terrain replay must use the original published control layer')
    source = json.loads(source_bytes)
    for f in source['features']:
        p = f['properties']
        if p['kind']=='water-level':
            p['water_level_m'] = p.pop('height_m')
            p['bank_height_m'] = 0.
    with TemporaryDirectory() as tmp:
        p = Path(tmp)/'old.geojson'
        p.write_text(json.dumps(source),encoding='utf-8')
        return Terrain.load(p,local)


def project_cases(first_path=None):
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    geom = lambda g:_local(g,origin)
    local = lambda f:geom(shape(f['geometry']))
    terrain = Terrain.load(ROOT/'map'/'layers'/'terrain.geojson',geom)
    landscape = ROOT/'twin'/'landscape'
    rules = json.loads((landscape/'ground.json').read_bytes())
    area = local(layers['campuses'][0]).buffer(250.)
    water = level_waters(layers,geom,rules,terrain,area)
    terrain.set_water([w for w,_ in water])
    grade_ties(terrain,water,layers,geom,json.loads((landscape/'terrain.json').read_bytes()))
    locks = json.loads((HERE/'frame-datum-lock.json').read_bytes())
    previous = published_first(first_path,geom,locks['first_terrain_sha256']) if first_path else None
    source = (HERE/'frame-edges.json').read_bytes()
    if hashlib.sha256(source).hexdigest()!=locks['mark_sha256']:
        raise ValueError('frozen pixel picks, crops or witness edges have changed')
    specs = json.loads(source)['cases']
    for spec in specs:
        blob = (ROOT/'bindings'/'cameras'/(spec['camera']+'.json')).read_bytes()
        lock = locks['cameras'][spec['camera']]
        if hashlib.sha256(blob).hexdigest()!=lock['camera_sha256']:
            raise ValueError('frozen camera has changed')
        shift = lock['camera_z_shift_m']
        cam = json.loads(blob)
        cam['position'][2] += shift
        target = next(local(f) for f in layers[spec['layer']] if f['properties']['id']==spec['target'])
        line = target if target.geom_type == 'LineString' else target.exterior
        lo,hi = spec['vertices_inclusive']
        knots = list(line.coords)[lo:hi+1]
        def project(model):
            xy = []
            for a,b in zip(knots,knots[1:]):
                xy.extend(model.edge_points(LineString([a,b]))[:-1] if model else [a])
            xy.append(knots[-1])
            xy = list(dict.fromkeys(xy))
            off = spec['offset_m']
            if model is None:
                elevations = [off+shift]*len(xy)
            elif spec['kind']=='water':
                elevations = [model.water_m[spec['target']][1]]*len(xy)
            else:
                elevations = [model.ground(x,y)+off for x,y in xy]
            pixels,depth = _project(cam,[[x,y,z] for (x,y),z in zip(xy,elevations,strict=True)])
            if min(depth)<=0:
                raise ValueError('unmeasurable projection behind camera')
            return pixels
        methods = [('before',None),('after',terrain)]
        if previous:
            methods.insert(1,('first',previous))
        pixels = {k:project(v) for k,v in methods}
        refs = np.asarray(spec['observed_px'],float)
        yield spec,pixels, {'camera':spec['camera'],'anchor':spec['anchor'],'camera_z_shift_m':shift,
                            **{k:errors(refs,v) for k,v in pixels.items()},'observations':len(refs)}


def review(original, target, region, pixels, metrics):
    src = Image.open(original).convert('RGB')
    if src.size != (1920,1080):
        raise ValueError('terrain review uses the native 1920 x 1080 reference')
    x,y,X,Y = region['crop']
    w,h = X-x,Y-y
    out = Image.new('RGB',(len(pixels)*(w+12)-12,h+48),'#1a2027')
    d = ImageDraw.Draw(out)
    for i,(k,p) in enumerate(pixels.items()):
        tile = src.crop((x,y,X,Y)); dr=ImageDraw.Draw(tile)
        dr.line([(u-x,v-y) for u,v in p],fill={'before':'#ff32a6','first':'#ffad61','after':'#2cdef0'}[k],width=2)
        for u,v in region['observed_px']:
            dr.ellipse((u-x-3,v-y-3,u-x+3,v-y+3),outline='white',width=2)
        ox = i*(w+12)
        out.paste(tile,(ox,36))
        mode = {'before':'Flat','first':'First grade','after':'Constrained grade'}[k]
        rms = metrics[k]['rms_px']
        d.text((ox+12,12),f'{mode}  ·  white = marked edge  ·  RMS {rms:.1f} px',fill='#faf5dd')
    out.save(target)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--review-dir', type=Path)
    ap.add_argument('--first-terrain', type=Path, help='the published e86cf01 terrain layer for exact replay')
    ap.add_argument('--require-gates', action='store_true')
    ap.add_argument('--local-frame', type=Path, action='append', help='native frame, in the listed case order')
    args = ap.parse_args()
    if (args.review_dir is None) != (args.local_frame is None):
        ap.error('review output and local frames are required together')
    report = {}
    for i,(case,pixels,metrics) in enumerate(project_cases(args.first_terrain)):
        report[case['id']] = metrics
        if args.review_dir:
            args.review_dir.mkdir(parents=True,exist_ok=True)
            review(args.local_frame[i],args.review_dir/(case['id']+'.png'),case,pixels,metrics)
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    if args.require_gates:
        for name,data in report.items():
            limit = data['before']['rms_px']
            if name=='dingxin-avenue-grade':
                limit = data.get('first',{}).get('rms_px',4.5982447806809885)
            if data['after']['rms_px']>limit+1e-7:
                raise SystemExit(f'{name}: corrected RMS exceeds its frozen gate ({limit:.8f} px)')

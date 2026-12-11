"""Measure the administrative building's front-face heading with two sets of facade lines."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from .panorama_plaza import intersection


def edge(image, ends):
    a,b=np.array(ends,float)
    run=np.linalg.norm(b-a); step=(b-a)/run; normal=np.array([-step[1],step[0]])
    ts=np.arange(0,run); offsets=np.arange(-6,6.01,.25)
    scan=a+ts[:,None,None]*step+offsets[None,:,None]*normal
    inten=map_coordinates(image,scan[:,:,::-1].transpose(2,0,1),order=1)
    contrast=np.abs(np.gradient(inten,axis=1))
    dx=offsets[np.argmax(contrast,axis=1)]
    valid=(np.abs(dx)<5.5)&(np.max(contrast,axis=1)>2.)
    for _ in range(2):
        model=np.polyfit(ts[valid],dx[valid],1)
        valid=valid&(abs(dx-np.polyval(model,ts))<1.75)
    if valid.sum()<25: raise ValueError('not enough visual contrast along this feature')
    slope,inter=np.polyfit(ts[valid],dx[valid],1)
    return np.array([a+normal*inter,b+normal*(slope*run+inter)]),int(valid.sum())


def measure(root=ROOT, image=None):
    cfg=json.loads((root/'bindings/panoramas/studies/admin-east-axis.json').read_bytes())
    size=cfg['working_size']; inputs=cfg['segments'];lines=[np.array(o['line']) for o in inputs]
    if image is not None:
        if hashlib.sha256(image.read_bytes()).hexdigest()!=cfg['source_face_sha256']:
            raise ValueError('unreviewed source JPEG')
        with Image.open(image) as src:
            im=np.asarray(src.resize((size,size),Image.Resampling.LANCZOS).convert('L'),float)
        for i,o in enumerate(inputs):
            traced,count=edge(im,o['seed'])
            if np.max(abs(traced-lines[i]))>.1 or count!=o['fit_scanline_count']:
                raise ValueError(f"image edge changed: {o['group']}")
    fits,checks=[intersection([l for l,o in zip(lines,inputs) if o['role']==r]) for r in ('fit','holdout')]
    layers=load_layers(root,('campuses','buildings'));orig=origin_of(layers)
    f=next(b for b in layers['buildings'] if b['properties']['id']==cfg['expected_building'])
    g=project_local(shape(f['geometry']),orig)
    unit=[]
    for m in cfg['map_axes']:
        v=np.array(g.geoms[m['part']].exterior.coords)
        a,b=(v[i] for i in m['vertices'])
        d=b-a
        if d[0]<=0: raise ValueError('wing axis no longer points east')
        unit.append(d/np.linalg.norm(d))
    az=np.degrees(np.arctan2(*np.sum(unit,axis=0)))
    yaw=lambda vp:float((az-np.degrees(np.arctan((vp[0]+.5-size/2)/(size/2))))%360.)
    return dict(scene=cfg['scene'],fit_vanishing_px=fits.round(5).tolist(),holdout_vanishing_px=checks.round(5).tolist(),
                delta_px=round(float(np.linalg.norm(checks-fits)),5),authored_east_axis_deg=round(float(az),5),
                approximate_front_grid_heading_deg=round(yaw(fits),5),other_lines_heading_deg=round(yaw(checks),5),
                camera_xy_m=None,camera_z_m=None,status='direction_evidence_only')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--check-source-jpeg',type=Path)
    a=p.parse_args();print(json.dumps(measure(a.root,a.check_source_jpeg),indent=2))

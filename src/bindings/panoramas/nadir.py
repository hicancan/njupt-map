"""Photographic controls for downward cube faces; all coordinates relative to the authored map.

For face width S, (u,v)=(2(x+.5)/S-1,1-2(y+.5)/S) for integer pixel centres.
A level camera with heading H sees a target of known height t at
(e,n) = cam_xy + (cam_z-t) R(H)(u,v), where R maps right/up-image to east/north.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from src.map.authored import WGS_TO_M, load_layers


def _predict(pose, uv, alt):
    a=np.radians(pose[3]); u,v=np.asarray(uv).T
    en=np.column_stack([np.cos(a)*u+np.sin(a)*v,-np.sin(a)*u+np.cos(a)*v])
    return pose[:2]+(pose[2]-alt)[:,None]*en


def photo_fit(uv,xyz,seed):
    """Estimate (E,N,up,yaw) from actual projected pixels; reject single-point extrapolations."""
    uv=np.asarray(uv,float); xyz=np.asarray(xyz,float)
    if len(uv)<3 or np.linalg.matrix_rank(uv-uv.mean(axis=0))<2:
        raise ValueError('need >=3 non-collinear pixel controls')
    res=least_squares(lambda p:(_predict(p,uv,xyz[:,2])-xyz[:,:2]).ravel(),seed,
                      loss='soft_l1',f_scale=3,bounds=([-np.inf,-np.inf,xyz[:,2].max()+.1,-np.inf],np.inf),
                      ftol=1e-11,xtol=1e-11,gtol=1e-11)
    if not res.success: raise ValueError(res.message)
    pose=res.x; pose[3]%=360.
    return pose


def read_photo_controls(root,terrain,scenes):
    files=sorted((Path(root)/'bindings/panoramas/nadir').glob('*.json'))
    features={f['properties']['id']:f for fs in load_layers(root,['buildings','ways','greens']).values() for f in fs}
    controls={}
    for path in files:
        doc=json.loads(path.read_text(encoding='utf-8')); sid=doc['source']; size=doc['size_px']
        if sid not in scenes or doc['face']!='d' or size!=scenes[sid]['face'] or sid in controls:
            raise ValueError(f'{path}: conflicting image-frame registration')
        uv=[]; xyz=[]; ids=[]
        for p in doc['points']:
            f=features[p['feature']]; geom=f['geometry']
            if 'outer_index' in p and geom['type']=='Polygon':
                vertex=geom['coordinates'][0][p['outer_index']]
            elif 'vertex_index' in p and geom['type']=='LineString':
                vertex=geom['coordinates'][p['vertex_index']]
            else:
                raise ValueError(f'Inconsistent feature type {p}')
            if vertex!=p['lonlat']:
                raise ValueError(f'{sid} revised polygon: re-review {p}')
            xy=np.asarray(WGS_TO_M(*p['lonlat']))-terrain.origin
            x,y=p['x_px'],p['y_px']
            if not (0<=x<size and 0<=y<size): raise ValueError(f'{sid} bad face pixel: {p}')
            uv.append([2*(x+.5)/size-1,1-2*(y+.5)/size])
            # Roof controls must name and lock the authored elevation; other
            # controls are wall/grade or pathway junctions at terrain elevation.
            offset=p.get('target_height_m_above_grade',0)
            if offset and (geom['type']!='Polygon' or f['properties'].get('height_m')!=offset):
                raise ValueError(f'{sid}: nominal roof height changed, re-review pixel {p}')
            xyz.append([*xy,terrain(*xy)+offset]); ids.append(p['feature'])
        controls[sid]=(np.asarray(uv),np.asarray(xyz),np.asarray(ids),path)
    return controls


def fit_photo_checked(uv,xyz,ids,seed):
    pose=photo_fit(uv,xyz,seed)
    baseline=np.linalg.norm(_predict(seed,uv,xyz[:,2])-xyz[:,:2],axis=1)
    errors=np.linalg.norm(_predict(pose,uv,xyz[:,2])-xyz[:,:2],axis=1)
    held=[]; poses=[]
    if len(np.unique(ids))<2: raise ValueError('need >=2 distinct features to validate image control')
    for ident in np.unique(ids):
        test=ids==ident
        p=photo_fit(uv[~test],xyz[~test],pose)
        held.extend(np.linalg.norm(_predict(p,uv[test],xyz[test,2])-xyz[test,:2],axis=1)); poses.append(p)
    return pose,baseline,errors,held,np.asarray(poses)

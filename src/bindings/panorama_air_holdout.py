"""Audit an aerial binding against *unfitted* corners on lateral panorama faces.

Snapshots are optional: place the original f/r/b/l faces in the standard media
directories to produce a marked contact sheet. No operation here changes aerial.json.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from src.bindings.panorama_air import CampusTerrain, ROOT, project, rnd, sphere_error, stats, wrap
from src.map.authored import WGS_TO_M, load_layers


SIDES={'f':0.,'r':90.,'b':180.,'l':-90.}


def angles(face,x,y,size):
    u,v=(2*(np.asarray([x,y])+.5)/size)-1
    return SIDES[face]+np.degrees(np.arctan2(u,1)),np.degrees(np.arctan2(v,np.hypot(u,1)))


def pixel(face, a, v, size):
    h=np.radians(wrap(a-SIDES[face]))
    if abs(h)>=np.pi/2: return None
    u=np.tan(h); vv=np.tan(np.radians(v))/np.cos(h)
    return (np.asarray([u,vv])+1)*size/2-.5


def audit(root=ROOT):
    root=Path(root); folder=root/'bindings/panoramas'; pose_file=folder/'aerial.json'
    aerial=json.loads(pose_file.read_text()); terrain=CampusTerrain(root)
    catalog={s['scene']:s for s in json.loads((root/'observations/panoramas/scenes.json').read_text())['scenes']}
    buildings={f['properties']['id']:f for f in load_layers(root,['buildings'])['buildings']}
    reports={}
    for path in sorted((folder/'oblique').glob('*.json')):
        data=json.loads(path.read_text()); sid=data['source']; size=data['size_px']
        rec=aerial['scenes'][sid]; pose=np.asarray([*rec['xy_m'],rec['z_m'],rec['heading_deg']])
        if size!=catalog[sid]['face']: raise ValueError(f'{sid} face size changed')
        xyz,observed,ids=[],[],[]
        for pt in data['points']:
            b=buildings[pt['feature']]; ll=b['geometry']['coordinates'][0][pt['outer_index']]
            if ll!=pt['lonlat'] or b['geometry']['type']!='Polygon':
                raise ValueError(f'review changed vertex: {sid}/{pt}')
            off=pt['target_height_m_above_grade']
            if off not in (0,b['properties']['height_m']): raise ValueError(f'review {sid} roof height')
            xy=np.asarray(WGS_TO_M(*ll))-terrain.origin
            if not(0<=pt['x_px']<size and 0<=pt['y_px']<size): raise ValueError(f'invalid pixel {pt}')
            xyz.append([*xy,terrain(*xy)+off]); ids.append(pt['feature'])
            observed.append(angles(pt['face'],pt['x_px'],pt['y_px'],size))
        xyz,observed,ids=np.asarray(xyz),np.asarray(observed),np.asarray(ids)
        if len(set(ids))<3: raise ValueError('need >=3 buildings for an oblique audit')
        def residual(p):
            a,v=project(p,xyz)
            return np.stack([wrap(a-observed[:,0])*np.cos(np.radians((v+observed[:,1])/2)),
                             v-observed[:,1]],axis=-1)
        def err(p):
            a,v=project(p,xyz)
            return sphere_error(a,v,observed[:,0],observed[:,1])
        def fit(keep):
            return least_squares(lambda p:residual(p)[keep].ravel(),pose,loss='soft_l1',f_scale=.6).x
        held=[]
        for ident in set(sorted(ids)):
            mask=ids!=ident; held.extend(err(fit(mask))[~mask])
        final=fit(np.ones(len(ids),bool))
        e=err(pose); projected=np.transpose(project(pose,xyz))
        rows=[]
        for pt,val,p in zip(data['points'],e,projected):
            pred=pixel(pt['face'],*p,size)
            rows.append({'face':pt['face'],'feature':pt['feature'],'outer_index':pt['outer_index'],
                         'observed_px':[pt['x_px'],pt['y_px']],
                         'binding_projected_px':None if pred is None else list(map(rnd,pred)),
                         'spherical_residual_deg':rnd(val)})
        reports[sid]={'n_features':len(set(ids)),'binding_external_error_deg':stats(e),
                      'separate_refit_whole_feature_holdout_deg':stats(held),
                      'separate_refit_delta_xy_m':rnd(np.linalg.norm(final[:2]-pose[:2])),
                      'separate_refit_delta_z_m':rnd(final[2]-pose[2]),
                      'separate_refit_delta_yaw_deg':rnd(wrap(final[3]-pose[3])),
                      'observation_path':path.relative_to(root).as_posix(),
                      'observation_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'corners':rows}
    return {'format':'campus-aerial-oblique-holdout/1',
            'method':'All pixels are independent of the aerial pose solver. Nominal roof elevations or visible wall/grade corners. Report great-circle error in degrees; optional diagnostic refits remove all corners on one entire building at a time, and never change the binding.',
            'aerial_binding_sha256':hashlib.sha256(pose_file.read_bytes()).hexdigest(),'scenes':reports}


def overlay(root,report,images,out):
    from PIL import Image, ImageDraw
    panels=[]
    for sid,entry in report['scenes'].items():
        for face in sorted({c['face'] for c in entry['corners']}):
            rows=[c for c in entry['corners'] if c['face']==face]
            image=Image.open(images/sid/(face+'.jpg')).convert('RGB')
            w,h=image.size; draw=ImageDraw.Draw(image)
            for c in rows:
                x,y=c['observed_px']; pred=c['binding_projected_px']
                draw.ellipse((x-8,y-8,x+8,y+8),outline='#00ffff',width=4)
                if pred:
                    u,v=pred
                    draw.line((x,y,u,v),fill='white',width=2)
                    draw.line((u-7,v,u+7,v),fill='#ff3600',width=4)
                    draw.line((u,v-7,u,v+7),fill='#ff3600',width=4)
            # Preserve the horizontal frame and the part of the original evidence
            # containing the marked observations, with comfortable context.
            ys=[y for c in rows for y in (c['observed_px'][1],c['binding_projected_px'][1])]
            ymin,ymax=max(0,int(min(ys))-128),min(h,int(max(ys))+128)
            image=image.crop((0,ymin,w,ymax)); image.thumbnail((1280,512))
            panel=Image.new('RGB',(1280,image.height+30),'#171e25');panel.paste(image,(0,0))
            d=ImageDraw.Draw(panel);d.text((9,image.height+8),f'{sid} {face}: photograph (cyan) vs binding (orange), {len(rows)} held-out corners.',fill='white')
            panels.append(panel)
    canvas=Image.new('RGB',(1280,sum(i.height for i in panels)));top=0
    for im in panels: canvas.paste(im,(0,top));top+=im.height
    out.parent.mkdir(parents=True,exist_ok=True);canvas.save(out)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--check',action='store_true');p.add_argument('--overlay',type=Path)
    p.add_argument('--images',type=Path);args=p.parse_args(); result=audit(args.root)
    out=args.root/'bindings/panoramas/oblique-holdout.json'
    msg=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    if args.check:
        if msg!=out.read_text(encoding='utf-8'):raise SystemExit('oblique holdout is stale')
    else: out.write_text(msg,encoding='utf-8',newline='\n')
    if args.overlay: overlay(args.root,result,args.images or args.root/'observations/panoramas',args.overlay)
    for sid,row in result['scenes'].items():print(sid,row['binding_external_error_deg'])

if __name__=='__main__':
    main()

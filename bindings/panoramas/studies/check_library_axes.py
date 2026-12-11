"""Cross-check the library stair station using photographed plumbs and promenade directions.

Only numerical picks are published; never replace the earlier free-camera rejection.
Run from the map checkout: python bindings/panoramas/studies/check_library_axes.py
"""
from __future__ import annotations
import argparse
import hashlib
import json
from math import atan2, degrees
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
import numpy as np
from src.bindings.panorama_visual import plumb_basis, basis, cube_ray
from src.bindings.panorama_ground import wrap, stats, rounded, ROOT
from src.bindings.panorama_air import CampusTerrain
from src.map.authored import load_layers, origin_of, project_local, shape

def run(data, root):
    for name,digest in data['input_sha256'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:
            raise ValueError(f'authored camera control changed: {name}')
    old=json.loads((root/data['historical_control_receipt']).read_bytes())
    width=data['input_width']; world=CampusTerrain(root)
    pr,ve=plumb_basis(data['verticals'],width)
    leaves=load_layers(root,names=['ways','campuses']);o=origin_of(leaves)
    fs={f['properties']['id']:f for f in leaves['ways']}
    axes=[]
    for k in data['reference_axes']:
        xy=np.array(project_local(shape(fs[k]['geometry']),o).coords)
        axes.append(degrees(atan2(*(xy[-1]-xy[0])))%180)
    west=(float(np.median(axes))+90)%360
    scaled=data['rear_face']; x0,y0,x1,y1=scaled['roi_xyxy_half_open']
    w,h=scaled['resampled_px']; yaw={};vps={}
    for role in ('fit','holdout'):
        e=[p for p in scaled['edge_lines'] if p['role']==role]
        m,t=[p['slope'] for p in e]; a,b=[p['u_at_row127'] for p in e]
        v=127+(b-a)/(m-t);u=a+m*(v-127)
        pixel=[x0+(u+.5)*(x1-x0)/w-.5,y0+(v+.5)*(y1-y0)/h-.5]
        r=basis([0,0,0,0,*pr])@cube_ray(dict(face='b',pixel=pixel),width)
        az=degrees(atan2(r[0],r[1]))%360
        yaw[role]=(west-az)%360
        vps[role]=dict(src_pixel=rounded(pixel),heading_deg=rounded(yaw[role]),vertical_angle_deg=rounded(np.rad2deg(np.arcsin(r[2]))))
    B=basis([0,0,0,yaw['fit'],*pr]); cs=old['controls']
    rays=np.array([B@cube_ray(c,width) for c in cs]);a=np.arctan2(rays[:,0],rays[:,1])
    pts=np.array([c['world_xyz_m'] for c in cs]);normals=np.column_stack((np.cos(a),-np.sin(a)))
    pairs={}
    for name,ix in data['control_pairs'].items():
        i=np.asarray(ix,dtype=int); xy=np.linalg.solve(normals[i],(normals[i]*pts[i,:2]).sum(1)); d=pts[:,:2]-xy
        heights=pts[:,2]-rays[:,2]*np.linalg.norm(d,axis=1)/np.linalg.norm(rays[:,:2],axis=1)
        held=np.abs(wrap(np.rad2deg(np.arctan2(d[:,0],d[:,1])-a))); kept=[j for j in range(len(cs)) if j not in ix]
        pairs[name]=dict(candidate_xy_m=rounded(xy),heights_above_grade_m=rounded(heights[i]-world(*xy)),unseen_horizontal_angles_deg=stats(held[kept].tolist()))
    offsets=np.array([p['candidate_xy_m'] for p in pairs.values()])
    return dict(scene=data['scene'],status='crosscheck_only',width=width,plumb_pitch_roll_deg=rounded(pr),held_wall_plumb_deg=ve,
                cross_axis_west_deg=rounded(west),source_axes_deg=rounded(axes),vanishing_pairs=vps,heading_repeat_difference_deg=rounded(abs(wrap(yaw['holdout']-yaw['fit']))),
                pair_solutions=pairs,max_pair_spread_m=rounded(max(np.linalg.norm(x-y) for x in offsets for y in offsets)),
                interpretation='The orientation observation is independent of all prior library point correspondences. Only the first-step pair gives plausible eye heights; the six other old points disagree. Disagreement cannot identify whether authored dimensions/heights, actual picked building part, or both differ. No full camera position or complete pose accepted. The historical resection remains unchanged.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--controls',type=Path);p.add_argument('--out',type=Path)
    a=p.parse_args();controls=a.controls or a.root/'bindings/panoramas/studies/library-axis-controls.json';out=a.out or a.root/'bindings/panoramas/studies/library-axis-result.json'
    res=run(json.loads(controls.read_text(encoding='utf-8')),a.root);out.write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
if __name__=='__main__':main()

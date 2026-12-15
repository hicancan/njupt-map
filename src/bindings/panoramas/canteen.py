"""Discriminate two western portals at the first canteen without certifying a camera.

Uses measured photo bearings, explicit geometric assumptions, and a genuine
withheld path-mouth check. Writes only review evidence; never a game pose.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from shapely.geometry import shape
from .air import ROOT,rnd,wrap
from .visual import basis,cube_ray,plumb_basis
from src.map.authored import load_layers,origin_of,project_local


def az(d):
    return np.degrees(np.arctan2(d[0],d[1]))


def solve(root=ROOT):
    folder=Path(root)/'bindings/panoramas/canteen'; source=folder/'controls.json'
    c=json.loads(source.read_text(encoding='utf-8')); w=c['measurement_width']
    l=load_layers(root,['campuses','buildings','entrances','ways']); origin=origin_of(l)
    features={f['properties']['id']:project_local(shape(f['geometry']),origin)
              for name,fs in l.items() for f in fs if name!='campuses' and f['geometry'] is not None}
    poly=np.asarray(features[c['building_id']].exterior.coords)
    pr,err=plumb_basis(c['verticals'],w)
    B=basis([0,0,0,0,*pr]); up=B.T@np.array([0,0,1])
    def ray(face,p):
        return cube_ray({'face':face,'pixel':p},w)
    def bearing(r):
        return az(B@ray(r['face'],r['pixel']))
    def dir_guess(r,world_vec):
        # A horizontal world line projects onto a great circle in a calibrated
        # panorama. Intersect that plane with the estimated local horizon.
        a,b=[ray(r['face'],v) for v in r['pixels']]
        direction=B@np.cross(up,np.cross(a,b))
        return (az(world_vec)-az(direction))%180
    def vertex_dir(r):
        i,j=r['vertices'];return poly[j]-poly[i]
    h=dir_guess(c['facade_edge'],vertex_dir(c['facade_edge']))
    h2=dir_guess(c['edge_check'],vertex_dir(c['edge_check']))
    wpt=np.asarray(features[c['street_check']['way']].coords)
    h3=dir_guess(c['street_check'],wpt[-1]-wpt[0])
    check=c['path']; target=np.asarray(features[check['way']].coords)[check['vertex']]
    angles_f=np.radians([h+bearing(c['door']),h+bearing(c['remote_roof_corner'])])
    dirs=np.column_stack((np.sin(angles_f),np.cos(angles_f)))
    low,high=check['lateral_mouth_interval_px']; bound=[bearing({**check,'pixel':[u,check['pixel'][1]]}) for u in (low,high)]
    cases={}
    for ident in c['candidate_entrances']:
        door=np.asarray(features[ident].coords[0]);corner=poly[c['north_roof_vertex']]
        # camera+t1*d1=door and camera+t2*d2=corner. This is an exact two-ray
        # construction with zero redundancy; the third XY is never optimised.
        d=np.linalg.solve(np.column_stack((dirs[0],-dirs[1])),door-corner)
        xy=door-d[0]*dirs[0]
        pred=az(target-xy)-h
        rotation=wrap(pred-bearing(check))
        bdiff=[float(wrap(pred-b)) for b in bound]
        closest=0. if bdiff[0]*bdiff[1]<=0 else min(map(abs,bdiff))
        cases[ident]={'conditional_xy_m':[rnd(v) for v in xy],'positive_depth':bool(min(d)>0),
            'held_path_centre_bearing_error_deg':rnd(abs(rotation)),
            'best_possible_visible_mouth_error_deg':rnd(closest)}
    return {'format':'campus-canteen-resection-check/1','scene':c['scene'],'status':'unresolved',
            'input_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'pitch_roll_deg':[rnd(v) for v in pr], 'held_vertical_error_deg':err,
            'hypothesized_look_heading_grid_deg':rnd(h),'independent_roof_edge_heading_deg':rnd(h2),
            'opposite_curb_heading_deg':rnd(h3),'held_path_proxy_xy_m':[rnd(v) for v in target],
            'conditional_cases':cases,'position':None,'accepted_heading':None,
            'scope':'Conditional intersection of two bearings to chosen vertices; not a measured camera fix. Opposite verge path, roof setback and zebra positions were not surveyed; metre accuracy and an eye elevation cannot be derived. No camera accepted.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT); parser.add_argument('--check',action='store_true')
    args=parser.parse_args(); result=solve(args.root); text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    out=args.root/'bindings/panoramas/canteen/check.json'
    if args.check:
        if out.read_text(encoding='utf-8')!=text: raise SystemExit('canteen diagnostic is stale')
    else: out.write_text(text,encoding='utf-8',newline='\n')
    print(text)

if __name__=='__main__':main()

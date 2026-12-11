#!/usr/bin/env python3
"""Read-only replay from the published raw cube measurements; no panorama/Git access."""
import json, argparse, math
from pathlib import Path
import numpy as np
def norm(v):
 v=np.asarray(v,dtype=float)
 return v/np.linalg.norm(v,axis=-1,keepdims=True)
def rad(a):return np.deg2rad(a)
def rz(h):
 h=rad(h);return np.array([[np.cos(h),np.sin(h),0],[-np.sin(h),np.cos(h),0],[0,0,1]])
def matrix(h,p,r):
 p,r=rad([p,r]); X=np.array([[1,0,0],[0,np.cos(p),-np.sin(p)],[0,np.sin(p),np.cos(p)]]);Z=np.array([[np.cos(r),-np.sin(r),0],[np.sin(r),np.cos(r),0],[0,0,1]])
 return rz(h)@np.array([[1,0,0],[0,0,1],[0,-1,0]])@Z@X
def ray(row):
 f=row['native_cube_face'];W,H=row['dimensions'];u,v=row['native_xy_top_left_pixel_center'];x=(u+.5)*2/W-1;y=(v+.5)*2/H-1
 return norm({'f':(x,y,1),'b':(-x,y,-1),'r':(1,y,-x),'l':(-1,y,x),'u':(x,-1,y),'d':(x,1,-y)}[f])
def main():
 p=argparse.ArgumentParser();p.add_argument('json',nargs='?',default=Path(__file__).with_name('named-relative.json'));d=json.load(open(p.parse_args().json));R=d['results']['primary_free_yaw'];angles=d['source_gravity_pitch_roll_deg'];a,b=[np.array([matrix(h,*angles[i])@ray(m['original_measurements'][i])for m in d['landmarks']])for i,h in enumerate([0,R['yaw_difference_deg']])]
 t=rz(-d['yaw_for_displaying_baseline_in_ENU_deg'])@norm(R['baseline_direction_global_display_only']);dn=(np.linalg.norm(np.cross(a,t),axis=1)+np.linalg.norm(np.cross(b,t),axis=1))*.5
 e=np.degrees(np.arcsin((np.cross(a,b)@t)/dn));co=(a*b).sum(axis=1);d1=(a@t-co*(b@t))/(1-co**2);d2=(co*(a@t)-b@t)/(1-co**2);assert max(abs(e-R['epipolar_signed_deg']))<.001,(e,R);assert np.all(d1>0)&np.all(d2>0);assert not {m['object'] for m in d['landmarks'] if m['role']=='fit'} & {m['object'] for m in d['landmarks'] if m['role']=='check'}
 print(f'{len(e)} positive ray pairs; held-out board={abs(e[0]):.4f}deg tower={abs(e[1]):.4f}deg')
if __name__=='__main__': main()

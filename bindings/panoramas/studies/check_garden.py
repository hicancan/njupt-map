"""Recompute numerical diagnostics from published feature measurements, no private pixels required."""
from pathlib import Path
import argparse, json, sys
import numpy as np
from shapely.geometry import LineString, shape, Point
from math import atan2, degrees, radians, sin, cos, atan
def calculate(M,c):
 sys.path.insert(0,str(M.resolve()))
 from src.map.authored import load_layers,origin_of,project_local
 from src.bindings.panorama_visual import basis,cube_ray
 B=M/'bindings/panoramas'
 air=json.loads((B/'aerial.json').read_bytes())['scenes'];G=json.loads((B/'ground.json').read_bytes())['scenes']
 l=load_layers(M,names=('campuses','buildings','ways'))
 o=origin_of(l);f={r['properties']['id']:project_local(shape(r['geometry']),o) for t in ('buildings','ways') for r in l[t]}
 def arr(x):return np.asarray(x).round(5).tolist()
 def phi(dx):return degrees(atan2(*dx))%360
 def az_ray(u):return degrees(atan((u-399.5)/400.0))
 def lines(rows):
  x,y,m,w=np.asarray(rows).T; coeff=np.c_[-m,1+0*m]/np.hypot(1,m)[:,None];intercept=(y-m*x)/np.hypot(1,m);return coeff,intercept
 def pct(a):return arr([np.median(a),max(a)])
 a=c['lakeside']; v=np.array(f['仙林/教2'].exterior.coords)
 delta=phi(v[13]-v[12]); F=a['fit_facade_lines_x_y_slope_contrast']; Q=a['check_facade_lines_x_y_slope_contrast']
 A,b=lines(Q); results=[]
 for n in (2,3,4):
  X,y=lines(F[:n]);vp=np.linalg.lstsq(X,y,rcond=None)[0];h=delta-180-az_ray(vp[0]);err=np.abs(A@vp-b)
  results.append(dict(n=n,vanishing_xy_px=arr(vp),heading_grid_deg=round(h,5),opposite_building_point_line_distance_px=arr(err)))
 h=results[0]['heading_grid_deg'];w=f['仙林/way/039'];corner=v[12]
 def station(h,u):
  a=radians(h+180+az_ray(u));n=np.array([sin(a),cos(a)])
  p=w.intersection(LineString([corner,corner-300*n]))
  if p.geom_type!='Point':raise ValueError(p)
  return np.array(p.coords[0])
 xy=station(h,a['footprint_proxy_b_face_u']);U=a['footprint_proxy_b_face_u'];S=np.array([station(h+dh,U+du) for dh in [-.4,.4] for du in [-5,5]])
 P=[];rays=[]
 for row in a['aerial_review_quasi_corner']:
  pose=air[row['scene']];P.append([*pose['xy_m'],pose['z_m']]);rays.append(basis([0,0,0,pose['heading_deg'],0,0])@cube_ray(row,800))
 P=np.array(P);rays=np.array(rays);t=np.linalg.lstsq(np.column_stack([rays[0],-rays[1]]),P[1]-P[0],rcond=None)[0];close=P+t[:,None]*rays; tri=close.mean(0)
 check=lambda scene,test:{r['source']:round(np.linalg.norm(test-r['xy_m']),5) for r in G[scene]['rays']}
 j=c['garden_lane'];p=[]
 for m,n in j['candidate_intersections']:
  pt=f[m].intersection(f[n]);assert pt.geom_type=='Point',pt;p.append(np.array(pt.coords[0]))
 return dict(lakeside=dict(fit_target_west_grid_deg=round(delta,5),vanishing_sensitivity=results,proxy_station_xy_m=arr(xy),corner_pixel_and_heading_sensitivity_bbox_xy_m=arr([S.min(0),S.max(0)]),candidate_to_icon_grade_hits_m=check('xl_gro_huayuan2',xy),aerial_quasi_corner_skew_m=round(np.linalg.norm(close[0]-close[1]),5),aerial_midpoint_xyz_m=arr(tri),aerial_midpoint_offset_from_map_plan_corner_m=round(np.linalg.norm(tri[:2]-corner),5)),garden_lane=dict(candidate_xy_m=arr(p),candidate_separation_m=round(np.linalg.norm(p[0]-p[1]),5),candidate_to_icon_grade_hits_m=[check('xl_gro_jxhuayuan',k) for k in p]))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('observations',type=Path);p.add_argument('--map-root',type=Path,default=Path('.'));p.add_argument('--check',action='store_true');a=p.parse_args();c=json.loads(a.observations.read_bytes());out=calculate(a.map_root,c)
 if a.check and out!=c['results']:raise ValueError('diagnostic changed')
 print(json.dumps(out,ensure_ascii=False,indent=2))

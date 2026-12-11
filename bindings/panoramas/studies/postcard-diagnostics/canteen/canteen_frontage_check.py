"""Recompute the local metric resection from private imagery picks only; no raw
imagery is distributed. Running this scripts prints output and edits no files."""
import argparse,hashlib,json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import Point,shape
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--study',type=Path,required=True);args=p.parse_args()
root=args.root.resolve();sys.path.insert(0,str(root))
from src.map.authored import load_layers,origin_of,project_local
from src.bindings.panorama_visual import basis,cube_ray
cfg=json.loads(args.study.read_text());A=json.loads((root/'bindings/panoramas/aerial.json').read_text())['scenes']; L=load_layers(root,('campuses','ways','entrances','buildings'));ori=origin_of(L)
M={f['properties']['id']:project_local(shape(f['geometry']),ori) for name in ['ways','entrances','buildings'] for f in L[name]}
ck=json.loads((root/'bindings/panoramas/canteen/check.json').read_text());H=ck['hypothesized_look_heading_grid_deg'];pr=ck['pitch_roll_deg']
gate=cfg['neighbor_reference'];Gh=gate['heading_grid_deg'];gpr=gate['pitch_roll_deg']
az=lambda v:np.degrees(np.arctan2(*v[:2])); wrap=lambda a:(a+180)%360-180
def vcam(f,u,v,yaw,pitchroll):return basis([0,0,0,yaw,*pitchroll])@cube_ray({'face':f,'pixel':[u,v]},800)
def eround(obj):
 if isinstance(obj,np.ndarray):return np.round(obj,5).tolist()
 if isinstance(obj,(np.floating,float)):return round(float(obj),5)
 if isinstance(obj,dict):return {k:eround(v) for k,v in obj.items()}
 if isinstance(obj,(list,tuple)):return list(map(eround,obj))
 return obj
def ray(sc,f,u):
 k=A[sc];a=np.deg2rad(k['heading_deg']+{'f':0,'r':90,'b':180,'l':270}[f]+np.degrees(np.arctan((u+.5-400)/400)));return np.array(k['xy_m']),np.array([np.sin(a),np.cos(a)])
def tri(a,b):
 o,d=ray(*a);p,dd=ray(*b);t=np.linalg.solve(np.array([d,-dd]).T,p-o);assert min(t)>0;return o+t[0]*d
def feature(obj):return tri(('xl_air_jxlq','r',obj['jxlq_right_x']),('xl_air_nanmen',*obj['nanmen_face_x']))
def gobs(q,yaw):return vcam(*q,yaw,pr)
def v_slope(v):return v[2]/np.linalg.norm(v[:2])
piers=cfg['controls']['frontage_piers'];lamps=cfg['controls']['sidewalk_masts']
points=np.array([feature(k) for k in piers]); xs=np.array([az(gobs(k['ground_face_xy'],0)) for k in piers]);d_mid=(points[2]+points[3])/2
def fit(yaw,indices=None):
 idx=np.arange(len(points)) if indices is None else np.array(indices)
 def err(z):
  v=points[idx]-z[:2];y=z[2] if yaw is None else yaw
  return wrap(np.degrees(np.arctan2(*v.T))-y-xs[idx])
 j=least_squares(err,[225,-560,H] if yaw is None else [225,-560]);return (np.append(j.x,yaw) if yaw is not None else j.x),j.fun
z,train=fit(H);xy=z[:2];hy=z[2]
holds=[];hill=[]
for obj in lamps:
 w=feature(obj);v=gobs(obj['ground_foot'],hy);d=w-xy;dist=np.linalg.norm(d)
 def agl(pick):return -v_slope(gobs(pick,hy))*dist
 eye=agl(obj['ground_foot']);tower=eye+v_slope(gobs(obj['ground_tip'],hy))*dist
 fu,fv,ff=obj['ground_foot'];rangee=[agl([fu,fv,ff+delta]) for delta in [-5,5]]
 holds.append(dict(mast=obj['id'],xy_in_aerial_frame_m=w,distance_m=dist,held_bearing_error_deg=wrap(az(d)-az(v)),eye_above_foot_m=eye,eye_interval_5px_m=sorted(rangee),implied_shaft_height_m=tower))
 hill.append(eye)
eye=float(np.mean(hill))
def bcam(f,u,v):return gobs([f,u,v],hy)
station_cases={};footprint=np.array(M['仙林/一食堂'].exterior.coords)
path_xy=np.asarray(M['仙林/way/1073'].coords[0]);floor=np.array(cfg['controls']['street_paint_back_pixels'])
for id in cfg['test_portals']:
 portal=np.asarray(M[id].coords[0]);shift=portal-d_mid;pp=xy+shift
 distance_to_paint=[]
 for u,v in floor:
  d=bcam('b',u,v);assert d[2]<0
  pt=pp-eye*d[:2]/d[2]
  distance_to_paint.append(float(min(M[wid].distance(Point(pt)) for wid in cfg['street_way_ids'])))
 # previous control pixels are in the 960-pixel raster; use centre-preserving conversion
 def old_dim(v):return (v+.5)*800/960-.5
 pathobs=az(bcam('b',old_dim(685),old_dim(512)))
 span=[wrap(az(path_xy-pp)-az(bcam('b',old_dim(u),old_dim(512)))) for u in (600,770)]
 # Third independent scene, for bearings only. The neighbouring road pose is conditional on grade/eye.
 other=[]
 for lc,w in zip(lamps,holds):
  npt=np.array(gate['xy_at_assumed_eye_1_6_m']);d=w['xy_in_aerial_frame_m']+shift-npt
  measured=vcam(*lc['neighbor_foot'],Gh,gpr)
  other.append(dict(id=lc['id'],bearing_error_deg=wrap(az(d)-az(measured)),range_m=np.linalg.norm(d)))
 station_cases[id]=dict(shift_m=shift,origin_shift_norm_m=np.linalg.norm(shift),conditional_xy_m=pp,
          two_lamp_checks_in_neighbor=other,
          old_north_roof_proxy_deg=wrap(az(footprint[23]-pp)-az(bcam('l',old_dim(669),old_dim(342)))),
          held_verge_path_centre_error_deg=wrap(az(path_xy-pp)-pathobs),
          smallest_verge_interval_error_deg=(0 if min(span)<=0<=max(span) else min(map(abs,span))),
          three_paint_lateral_errors_m=distance_to_paint)
resp=dict(local_aerial_frame=dict(pierson_xy_m=points,central_bay_midpoint_m=d_mid,xy_m=xy,front_grid_deg=hy,pier_training_errors_deg=train),
          whole_mast_pair_holdout=holds,held_median_abs_deg=float(np.median(np.abs([v['held_bearing_error_deg'] for v in holds]))),
          held_max_abs_deg=float(max(abs(v['held_bearing_error_deg']) for v in holds)),
          independent_height_mean_m=eye, independent_height_disagreement_m=abs(np.diff(hill)[0]),map_anchor_cases=station_cases,
          sensitivity=dict(other_eave_yaw_fixed=fit(ck['independent_roof_edge_heading_deg'])[0],free_yaw=fit(None)[0],outer_four_piers_only=fit(H,[0,1,4,5])[0]),accepted_pose=None)
resp['local_aerial_frame']['piers_xy_m']=resp['local_aerial_frame'].pop('pierson_xy_m')
if 'result' in cfg: assert eround(resp)==cfg['result'],'Study stale; check geometric inputs and pick conventions'
print(json.dumps(eround(resp),indent=2,ensure_ascii=False))

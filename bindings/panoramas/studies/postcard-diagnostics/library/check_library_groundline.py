"""Private images not required: numeric checks of the same lawn-paving boundary in independent camera views; no new pose is emitted."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from math import degrees,atan2
def api(root):
 sys.path.insert(0,str(root.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray
 from src.bindings.panorama_air import CampusTerrain
 from src.map.authored import load_layers,origin_of,project_local,shape
 return basis,cube_ray,CampusTerrain,load_layers,origin_of,project_local,shape
def run(a,c):
 b,ray,T,L,O,P,sh=api(a);r=c['rows'];m=json.loads((a/'bindings/panoramas/aerial.json').read_bytes())['scenes']
 old=json.loads((a/'bindings/panoramas/studies/library-axis-result.json').read_bytes());terrain=T(a);sl=old['vanishing_pairs'];orient=[sl['fit']['heading_deg'],*old['plumb_pitch_roll_deg']]
 scenes=list(r)[:2];nT='xl_gro_tusuguan'
 def raw_rays(s,rows):return np.array([ray(dict(face=r[s]['face'],pixel=z['pixel']),r[s]['width']) for z in rows])
 def nfit(v):
  n=np.linalg.svd(v,full_matrices=False)[2][-1];return n
 def ares(x):return np.degrees(np.arcsin(np.clip(np.abs(x),0,1)))
 def wrot(s):
  hpr=[m[s]['heading_deg'],0,0] if s in scenes else orient
  return b([0,0,0,*hpr])
 def solved_line(group):
  norms=[];bs=[];result={}
  for s in scenes:
   fit=[p for p in r[s]['samples'] if p['role']==group];test=[p for p in r[s]['samples'] if p['role']!=group]
   rot=wrot(s);n=rot@nfit(raw_rays(s,fit));norms.append(n);pos=np.r_[m[s]['xy_m'],m[s]['z_m']];bs.append(n@pos);result[s]=dict(held_angular_deg=ares(raw_rays(s,test)@(rot.T@n)).tolist())
  # intersect 2 planes independently of terrain; choose a reporting y slice only, not a ground height
  n=np.array(norms);M=n[:,[0,2]];XZ=lambda y:np.linalg.solve(M,np.array(bs)-n[:,1]*y);D=np.cross(*norms);D=D*np.sign(D[1])/np.linalg.norm(D)
  result['plane_angle_deg']=np.rad2deg(np.arccos(np.clip(abs(norms[0]@norms[1]),0,1)));result['ray_to_ray_line_ENU_per_north_m']=(D/D[1]).tolist()
  result['at_north_m']={str(y):dict(xz_m=XZ(y).tolist(),grade_z=terrain(XZ(y)[0],y)) for y in [-250,-193,-140]}
  return result,D,XZ
 lines={}; XZ=None
 for role in ['holdout','fit']:
  lines[role],D,XZ=solved_line(role)
 checks={}
 source=r[nT]['samples'];fit=[p for p in source if p['role']=='fit' and p['pixel'][0]!=3138];test=[p for p in source if p['role']=='holdout' and p['pixel'][0]!=1913]
 nstep=wrot(nT)@nfit(raw_rays(nT,fit)); held=ares(raw_rays(nT,test)@(wrot(nT).T@nstep))
 checks['rear_curb_vanish_error_deg']=np.degrees(np.arcsin(abs(D@nstep)))
 checks['rear_held_angular_deg']=held.tolist()
 q=c['stairs'];layers=L(a,names=['ways','campuses']);o=O(layers);ways={p['properties']['id']:p for p in layers['ways']};pts=np.array([min(list(P(sh(ways[k]['geometry']),o).coords), key=lambda p:p[1]) for k in q['world_ways']]);pt=pts.mean(0)
 vec=wrot(nT)@ray(dict(face=q['face'],pixel=q['central_hedge_ground_pixel']),q['width']);az=atan2(*vec[:2]); rj=m['xl_air_jxlq'];s0=np.r_[rj['xy_m'],rj['z_m']];sr=wrot('xl_air_jxlq')@ray(dict(face='f',pixel=q['aerial_jxlq_lower_hedge_pixel']),2560);surface=s0+sr*((pt[1]-s0[1])/sr[1]);
 checks['paired_stair_toe_xy_m']=pts.tolist(); checks['lower_hedge_az_el_deg']=[degrees(az),degrees(np.arcsin(vec[2]))];checks['aerial_hedge_intersect_at_toe_northing_xyz_m']=surface.tolist();checks['aerial_hedge_intersect_minus_authored_midpoint_x_z_m']=[surface[0]-pt[0],surface[2]-terrain(*pt)]
 def delta(x):
  return ((x+180)%360)-180
 for k,z in old['pair_solutions'].items():
  xy=np.array(z['candidate_xy_m']);v=pt-xy;xline,zline=XZ(xy[1]);p=np.array([xline,xy[1],zline]);cz=(nstep@p-nstep[:2]@xy)/nstep[2]; d=surface[:2]-xy
  checks[k]={'new_hedge_authored_xtrack_m':xy[0]+v[1]*np.tan(az)-pt[0],'new_hedge_authored_angle_deg':delta(degrees(atan2(*v))-degrees(az)),'new_hedge_aerial_alternative_bearing_deg':delta(degrees(atan2(*d))-degrees(az)),'camera_above_DEM_m_from_measured_curb_at_same_y':cz-terrain(*xy),'station_east_of_reconstructed_lawn_m':xy[0]-xline}
 stats=dict(new_full_poses=0,scope='Independent new constraints, not full camera positions. Two unknown aerial pose biases and epoch/curb shape differences are not removed by agreement of subsets. Relative vertical errors and large grass-line to authored grade mismatch must be resolved before scoring physical eye height.',split_halves=lines,checks=checks)
 def clean(v):
  if isinstance(v,dict):return {str(k):clean(t) for k,t in v.items()}
  if isinstance(v,list):return [clean(t) for t in v]
  if isinstance(v,(np.floating,float)):return round(float(v),5)
  return v
 return clean(stats)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--controls',type=Path,default=Path(__file__).with_name('library-groundline-controls.json'));p.add_argument('--out',type=Path);a=p.parse_args();s=json.dumps(run(a.root,json.loads(a.controls.read_bytes())),indent=2,ensure_ascii=False)+'\n'
 if a.out:a.out.write_text(s)
 else:print(s,end='')

"""Independent frozen-numerics replay. python check_nan2_crossroad.py --map-root ../njupt-map"""
import argparse,json,hashlib,sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString
def check(root, inp):
 sys.path.insert(0,str(root.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray,plumb_basis,yaw_fit
 from src.bindings.panorama_air import CampusTerrain
 def N(a):return np.array(a).round(5).tolist()
 def at(a):return json.loads(a.read_bytes())
 I=at(inp);T=CampusTerrain(root)
 for path,want in I['map_inputs_sha256'].items():assert hashlib.sha256((root/path).read_bytes()).hexdigest()==want,path
 def raw(f,uv):return cube_ray(dict(face=f,pixel=uv),800)
 tilt,per=plumb_basis(I['gravity'],800);W=I['ramp_ties']; U=np.array([raw(i['face'],i['pixel']) for i in W]);XY=np.array([i['xy_m'] for i in W]);pts=np.c_[XY,[T(*x) for x in XY]];level=U@basis([0,0,0,0,*tilt]).T;az=np.rad2deg(np.arctan2(level[:,0],level[:,1]))
 def solution(m):
  q,e=yaw_fit(pts,az,m,[168.,-260]);g=q.x;B=basis([0,0,0,g[2],*tilt]);D=U@B.T
  z=pts[:,2]-np.linalg.norm(XY-g[:2],axis=1)*D[:,2]/np.linalg.norm(D[:,:2],axis=1)
  # Equal group weight: first median each object's measurements, then median both groups.
  zz=np.median([np.median(z[np.array([o['group']==group for o in W])&m]) for group in set(o['group'] for o,k in zip(W,m) if k)])
  return g,B,z,e,zz
 m=np.array([i['role']=='fit' for i in W]);g,B,z,e,zz=solution(m); terr=float(T(*g[:2])); H=g[:2]
 def yaw(v):return np.rad2deg(np.arctan2(v[0],v[1]))
 def bcheck(o):
  d=B@raw(o['face'],o['pixel']);ref=np.asarray(o['xy_m'])-H;return dict(id=o['id'],deg=N(abs((yaw(d)-yaw(ref)+180)%360-180)),meaning=o['kind'])
 C=I['nw_verge_full_holdout'];cl=LineString(C['ortho_xy_m']);trace=[]
 for f,u,v in C['ground_face_u_v']:
  d=B@raw(f,[u,v]);sect=LineString([H,H+d[:2]*500]).intersection(cl)
  if sect.is_empty:trace.append(dict(face=f,pixel=[u,v],status='outside finite aerial trace'));continue
  XYp=np.array(sect.coords)[0];zy=T(*XYp)-np.linalg.norm(XYp-H)*d[2]/np.linalg.norm(d[:2]);trace.append(dict(face=f,pixel=[u,v],eye_estimate_m=N(zy),delta_to_frozen_eye_m=N(zy-zz)))
 zs=[abs(a['delta_to_frozen_eye_m']) for a in trace if 'delta_to_frozen_eye_m' in a]
 group_lo={};
 for gp in sorted(set(o['group'] for o in W)):
  mask=np.array([i['group']!=gp for i in W]);og,_,oz,er,ogz=solution(mask)
  group_lo[gp]=dict(fit_xyz_m=N([*og[:2],ogz]),held_bearing_deg=N(er[~mask]),held_eye_differences_m=N(oz[~mask]-ogz))
 return dict(scene=I['scene'],status='provisional_diagnostic',source_input_sha256=hashlib.sha256(inp.read_bytes()).hexdigest(),fit_objects=['north_arm_hump','south_arm_hump'],level_from=['library_stone_pier','LAN12_wing_end'],xy_m=N(H),z_m=N(zz),grid_yaw_pitch_roll_deg=N([g[2],*tilt]),cube_rdf_to_enu=N(B),local_terrain_m=N(terr),eye_height_m=N(zz-terr),ramp_measurements=[dict(id=i['id'],group=i['group'],role=i['role'],bearing_error_deg=N(q),inferred_eye_m=N(zy),height_delta_m=N(zy-zz)) for i,q,zy in zip(W,e,z)],plumb_checks=[dict(id=i['id'],plane_error_deg=a) for i,a in zip([u for u in I['gravity'] if u['role']=='holdout'],per)],independent_bearing_checks=[bcheck(o) for o in I['unfitted_bearing_checks']],nw_curb_height_check=dict(samples=trace,whole_object_median_abs_m=N(np.median(zs)),whole_object_max_abs_m=N(max(zs))),leave_whole_ramp_out=group_lo,decision='Physically identified south-east library junction. Road-only 6-DOF candidate can be replayed, but keep it out of supported_pose: an unfitted banner mast misses the 1-degree limit, and upper library corner vs 2D author footprint is a non-homologous height/setback check. Do not erase the failed mast by pruning it after the fit. Raw photograph vs game render and walking have not been reviewed here.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--map-root',required=True,type=Path);p.add_argument('--inputs',type=Path,default=Path(__file__).with_name('nan2-crossroad-inputs.json'));a=p.parse_args();print(json.dumps(check(a.map_root,a.inputs),indent=2,ensure_ascii=False))

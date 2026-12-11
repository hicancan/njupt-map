"""Map-free inter-ray checks of the newly recognised lakeside terrace; no released camera."""
import argparse,json,hashlib,sys,numpy as np
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=a.root;sys.path.insert(0,str(r))
from src.bindings.panorama_air import CampusTerrain
from src.bindings.panorama_visual import basis,cube_ray,project_fit
from src.map.authored import WGS_TO_M
tr=CampusTerrain(r);A=json.loads((r/'bindings/panoramas/aerial.json').read_bytes())['scenes'];S=['xl_air_nanmen','xl_air_jxlq'];F=['f','r']
controls={'rail_at_pointed_north_terminal':[(415,1999),(1868,1700)],'landward_step_at_white_apron':[(521,1986),(1908,1692)],'region_centre_not_corner_not_station':[(538,1978),(1913,1687)],'white_apron_far_end':[(544,1984),(1918,1690)]}
def localz(k,q):
 z=json.loads((r/f'bindings/panoramas/nadir/{k}.json').read_bytes());wp=[];rr=[];gr=[]
 for p in z['points']:
  xy=np.array(WGS_TO_M(*p['lonlat']))-tr.origin;wp.append([*xy,tr(*xy)]);rr.append(cube_ray(dict(face='d',pixel=[p['x_px'],p['y_px']]),2560));gr.append(p['feature'])
 wp,rr=np.array(wp),np.array(rr);Q,er=project_fit(wp,rr,np.ones(len(rr),bool),q[:3]);folds={}
 for j in sorted(set(gr)):
  keep=np.array(gr)!=j;qq,e=project_fit(wp,rr,keep,Q.x[:3]);folds[j]={'held_deg':e[~keep].tolist(),'fit_params':qq.x.tolist()}
 return Q.x,{'held_whole_groups':folds,'training_errors_deg':er.tolist()}
raw=[np.r_[A[k]['xy_m'],A[k]['z_m'],A[k]['heading_deg'],0,0] for k in S];sensitivity=[localz(k,q) for k,q in zip(S,raw)]
def run(poses):
 o={}
 for n,ps in controls.items():
  V=np.array([basis(q)@cube_ray(dict(pixel=p,face=f),2560) for p,q,f in zip(ps,poses,F)]);C=np.array([q[:3] for q in poses]);ts=np.linalg.lstsq(np.stack([V[0],-V[1]],axis=1),C[1]-C[0],rcond=None)[0];P=C+V*ts[:,None];m=P.mean(0)
  # XY from horizontal rays only, with no forced z equality.
  th=np.linalg.solve(np.stack([V[0,:2],-V[1,:2]],axis=1),C[1,:2]-C[0,:2]);H=C+V*th[:,None]
  o[n]=dict(closest_ray_midpoint_xyz_m=m.tolist(),ray_separation_m=float(np.linalg.norm(P[0]-P[1])),angle_deg=float(np.rad2deg(np.arccos(V[0]@V[1]))),height_above_terrain_m=float(m[2]-tr(*m[:2])),xy_only_intersection_m=H[0,:2].tolist(),height_disagreement_at_xy_m=abs(float(H[0,2]-H[1,2])),height_at_xy_by_aerial_m=H[:,2].tolist())
 return o
out={'scene':'xl_gro_ylhj_day','status':'lake_terrace_visually_identified_global_eye_unresolved','what_is_visible':'The ground left face shows a short stair and a separate protruding seating platform, while the right face shows the elongated line of pale stone seats with regularly repeated uprights narrowing toward a terminal. Both independent aerial originals show a pale ribbon of stone with repeated dark gaps, a widened apron beside grove and a pointed far terminal. They corroborate this physical stretch of lakeshore. Tree cover hides the smaller extremity, the camera itself and the backs of the commemorative plaques.','sources':dict(commit='85768499bc303656574d180da65413a133bb1f40',air_names=S,face_names=F,face_size_px=2560,controls_original_pixels=controls),'official_four_parameter_aerials':run(raw),'sensitivity_fit_each_aerial_in_6dof_from_nadir_only':run([j[0] for j in sensitivity]),'nadir_sensitivity_diagnostics':{k:d for k,(_,d) in zip(S,sensitivity)},'inference':'No claim that any two similar upright slots correspond one-for-one, or that the centre of the observed apron is the camera. Even matching an elongated physical outline does not validate eye height: keep both individual ray heights and skew; near-planar nadir refit alone does not repair oblique rays. The usable new handoff is the footprint of the terrace and its approximate absolute horizontal neighborhood only. No runtime camera, render/appearance or navigation approval.'}
a.output.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n');print(out['official_four_parameter_aerials']['region_centre_not_corner_not_station'])

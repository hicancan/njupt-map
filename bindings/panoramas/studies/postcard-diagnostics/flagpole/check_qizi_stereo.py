"""Rebuild cross-station height checks; no private photographs are required."""
import argparse,json,sys
from pathlib import Path
import numpy as np
def check(root,record):
 sys.path.insert(0,str(root.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray,project_fit,angle
 H=root/'bindings/panoramas'
 from src.bindings.panorama_air import CampusTerrain
 T=CampusTerrain(root)
 read=lambda p:json.loads(p.read_bytes())
 ground=read(H/'ground-visual.json')['scenes'];air=read(H/'aerial.json')['scenes']['xl_air_nanmen'];positions={**ground,'xl_air_nanmen':air}
 def vec(r):
  return cube_ray(dict(face=r[0],pixel=r[1:3]),r[3] if len(r)>3 else 800)
 Q=ground['xl_gro_qizi'];qC=np.array([*Q['xy_m'],Q['z_m']]); rows=[];pts=[];raw=[]; zi=[]
 numeric=lambda a:np.asarray(a).round(5).tolist()
 for ob in record['observations']:
  stations=list(ob['views']);assert stations[-1]=='xl_gro_qizi'
  CC=[];V=[]
  for s in stations:
   cam=positions[s];B=np.asarray(cam['cube_rdf_to_enu']) if s!='xl_air_nanmen' else basis([0,0,0,cam['heading_deg'],0,0]);CC.append([*cam['xy_m'],cam['z_m']]);V.append(B@vec(ob['views'][s]))
  CC=np.array(CC);V=np.array(V)
  co=np.column_stack([V[0],-V[1]]);dist=np.linalg.lstsq(co,CC[1]-CC[0],rcond=None)[0];ends=CC[:2]+dist[:,None]*V[:2];P=ends.mean(0);Qeye=P[2]-np.linalg.norm(P[:2]-qC[:2])*V[2,2]/np.linalg.norm(V[2,:2]);zi.append(Qeye)
  pts.append(P);raw.append(vec(ob['views'][stations[-1]]));rows.append(dict(id=ob['id'],group=ob['group'],pair=stations[:2],skew_m=numeric(np.linalg.norm(ends[0]-ends[1])),intersection_angle_deg=numeric(angle(V[0],V[1])),xyz_m=numeric(P),qizi_as_frozen_eye_estimate_m=numeric(Qeye)))
 visits=Q['eye_elevation_ties'];zs=np.array([t['z_estimate_m'] for t in visits.values()])
 g=np.asarray(zi);r0=np.median(g[:3]);r1=np.median(g[3:]); all6=np.asarray(pts);raw=np.asarray(raw);f=np.ones(6,dtype=bool)
 # Alternative 6-parameter diagnostic: use two entire new groups, then reproject every old horizontal check as independent whole groups.
 fit,er=project_fit(all6,raw,f,qC)
 B=basis(fit.x); cfg=read(H/'visual/xl_gro_qizi.json')
 old=[]
 for c in cfg['controls']:
  if c['role']!='holdout':continue
  ray=B@cube_ray(c,800);target=np.array(c['world_xy_m']);v=target-fit.x[:2]
  old.append(dict(id=c['feature_id'],angle_deg=numeric(angle(np.r_[v,0],np.r_[ray[:2],0]))))
 oldZ=[]
 for row in cfg['surface_height_ties']:
  c=next(c for c in cfg['controls'] if c['feature_id']==row['feature_id']);p=np.array(c['world_xy_m']);v=B@cube_ray(row,800);wz=T(*p);oldZ.append(numeric(wz-np.linalg.norm(p-fit.x[:2])*v[2]/np.linalg.norm(v[:2])-fit.x[2]))
 vertical={}
 for row in record['outside_plumbs']:
  a,b=[cube_ray(dict(face=row['face'],pixel=q),800) for q in row['endpoints_800']]
  N=np.cross(a,b);N/=np.linalg.norm(N)
  vertical[row['id']]={name:numeric(np.degrees(np.arcsin(min(1.,abs((BB@N)[2]))))) for name,BB in [('frozen',np.asarray(Q['cube_rdf_to_enu'])),('new_stereo',B)]}
 return dict(independent_plumb_plane_error_deg=vertical,triangulations=rows,scope='All inferred heights share the station/affine network; report ray skew, not independent absolute survey error. Neither video, old gate column alignment nor a moving flag is used as a stereo target.',old_fixed_xy_attitude=dict(mast_set_eye_m=numeric(r0),bollard_set_eye_m=numeric(r1),group_medians_disagreement_m=numeric(abs(r1-r0)),old_grade_minimax_bound_m=numeric((max(zs)-min(zs))/2),all_prior_grade_estimates_m=numeric(zs)),two_group_resection_diagnostic=dict(xy_m=numeric(fit.x[:2]),z_m=numeric(fit.x[2]),grid_heading_pitch_roll_deg=numeric(fit.x[3:]),all_6_fit_angle_deg=numeric(er),complete_old_held_azimuth=old,old_three_grade_residuals_m=numeric(oldZ),max_old_grade_residual_m=numeric(max(abs(np.asarray(oldZ)))),eye_height_above_grade_m=numeric(fit.x[2]-T(*fit.x[:2]))))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('inputs',type=Path);p.add_argument('--map-root',type=Path,required=True);p.add_argument('--check',action='store_true');a=p.parse_args();d=json.loads(a.inputs.read_bytes());r=check(a.map_root,d)
 if a.check and r!=d['results']:raise ValueError('updated inputs change results')
 print(json.dumps(r,ensure_ascii=False,indent=2))

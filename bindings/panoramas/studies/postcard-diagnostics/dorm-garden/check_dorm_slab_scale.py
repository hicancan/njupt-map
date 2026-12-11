"""Direct metric scale from repeat spacing and four measured native quadrilaterals. No private photos needed."""
import json,argparse,sys
from pathlib import Path
import numpy as np
def calc(M,d):
 sys.path.insert(0,str(M.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray
 from src.bindings.panorama_air import CampusTerrain
 Tb=CampusTerrain(M);x,y=d['conditional_grid_xy_m'];stencil=np.array([[(Tb(x+1,y)-Tb(x-1,y))/2,(Tb(x,y+1)-Tb(x,y-1))/2]])
 periods=[np.diff(q['crest_chainage_m']) for q in d['aerial_transects']];by_window={w:np.concatenate([p for q,p in zip(d['aerial_transects'],periods)if q['window']==w])for w in sorted({q['window']for q in d['aerial_transects']})}; med={k:round(np.median(v),4)for k,v in by_window.items()};allp=np.concatenate(periods);span=np.quantile(allp,[.1,.5,.9])
 unit=lambda x:x/np.linalg.norm(x,axis=-1,keepdims=True); summary=lambda x:np.asarray(x).round(4).tolist()
 fits=[]
 for pr in d['tilt_p_r_deg']:
  B=basis([0,0,0,d['conditional_heading_deg'],*pr]);Q={}
  for rec in d['slabs']:
   def frame(uv):
    v=np.array([B@cube_ray(dict(face=rec['face'],pixel=p),3200)for p in uv]);e=unit(np.cross(v,np.roll(v,-1,axis=0)));a,b=unit(np.cross(e[[0,1]],e[[2,3]]));n=unit(np.cross(a,b));g=-n[:2]/n[2];return g,abs(np.degrees(np.arcsin(np.clip(a@b,-1,1))))
   uv=np.array(rec['fitted_native_3200_px']);g,ort=frame(uv);rng=np.random.default_rng(1212);s=np.array([frame(uv+rng.uniform(-1.,1.,uv.shape))[0] for k in range(100)]);Q[rec['face']+'/'+rec['id']]={'gradient_east_north':summary(g),'corner_axis_departure_from_right_angle_deg':round(ort,3),'one_native_px_perturb_range_p10_p90_e_n':summary(np.quantile(s,[.1,.9],axis=0))}
  G={}
  for f,pix in d['four_same_side_intervals_px800'].items():
   vec=np.array([B@cube_ray(dict(face=f,pixel=p),800) for p in pix])
   for model,slope in [('horizontal',[0.,0.]),('project_DEM_tangent',stencil[0])]:
    t=1/(vec[:,:2]@slope-vec[:,2]);steps=np.linalg.norm(np.diff(vec[:,:2]*t[:,None],axis=0),axis=1);G[f+'/'+model]={'four_interval_lengths_in_eye_heights':summary(steps),'height_from_med_cadence_over_med_interval_m':round(span[1]/np.median(steps),4),'height_from_each_aerial_window_medians_m':[round(m/np.median(steps),4)for m in med.values()],'cadence_10_90_over_interval_median_m':summary(span[[0,2]]/np.median(steps))}
  fits.append({'pitch_roll_deg':pr,'ground_quad_plane_checks':Q,'spacing':G})
 return {'project_DEM_local_grade_e_n':summary(stencil[0]),'window_median_cadence_m':med,'all_crest_spacings_p10_median_p90_m':summary(span),'apparent_spacing_sample_count':len(allp),'fits':fits}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();j=json.loads(a.source.read_bytes());out=calc(a.map_root,j)
 if a.check:assert out==j['results']
 print(json.dumps(out,indent=2))

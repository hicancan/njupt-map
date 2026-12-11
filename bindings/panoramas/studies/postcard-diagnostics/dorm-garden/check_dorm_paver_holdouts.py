"""Standalone re-sampling of the exact frozen paver observations; no new image points or private media."""
from pathlib import Path
import sys,json,argparse,types
import numpy as np
def run(M,src,d,engine):
 # Reuse precisely the checked forward model, not a second hand-coded version. These small substitutions
 # expose the data mask, seed and per-ray diagnostics which the basic path check keeps internal.
 s=engine.read_text().split("if __name__=='__main__':")[0]
 assert "r=least_squares(residual,s," in s and "for mode in ['DEM','local_horizontal']" in s
 s=s.replace("for mode in ['DEM','local_horizontal']","for mode in c['modes']").replace("solve(pr,mode,s0)","solve(pr,mode,np.array(c['mask']))").replace("'fit_model':model","'pixel_signed_angular_error_deg':rnd(err),'horizontal_raycast_distance_m':rnd(t),'fit_model':model")
 ns={};exec(compile(s,'frozen-dorm-paver-forward-model','exec'),ns);calc=ns['calc']
 uv=np.array(src['seam_ground_pixels800']['f']+src['seam_ground_pixels800']['b']);masks={'all':list(range(len(uv))),'near_only':np.flatnonzero(uv[:,1]>=490).tolist(),'far_only':np.flatnonzero(uv[:,1]<=525).tolist(),'front_only':list(range(len(uv)//2)),'rear_only':list(range(len(uv)//2,len(uv)))}
 out=[]
 for tag,indices in masks.items():
  for i,start in enumerate(([175.324,144.312,1.6,136.5],[168,152,.9,125],[182,135,2.5,150],[174,140,2.8,132]) if tag=='all' else [[175.324,144.312,1.6,136.5]]):
   j=dict(src,mask=indices,start=start,modes=['DEM'],ground_plumb_fits_pitch_roll_deg=src['ground_plumb_fits_pitch_roll_deg'][:1]);r=calc(M,j,d)[0];E=np.array(r['pixel_signed_angular_error_deg']);t=np.array(r['horizontal_raycast_distance_m']);held=np.array(sorted(set(range(len(E)))-set(indices)),int);sel=np.argsort(abs(E))[-4:][::-1]
   out.append({'mask':tag,'start_xyzheight_yaw':start,'mask_indices':indices,'xy_h_yaw':r['xy_height_above_ground_yaw'],'active_bounds':r['active_bounds'],'fit_median_max_deg':np.round([np.median(abs(E[indices])),max(abs(E[indices]))],4).tolist(),'withheld_median_max_deg':np.round([np.median(abs(E[held])),max(abs(E[held]))],4).tolist() if len(held) else None,'unseen_worst_or_all_four':[['f' if k<len(E)//2 else 'b',uv[k].tolist(),float(E[k]),float(t[k])]for k in sel],'outside_aerial_curve_count':r['outside_digitized_path_count']})
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--dir',type=Path,default=Path('.'));p.add_argument('--check',action='store_true');a=p.parse_args();rd=lambda name:json.loads((a.dir/name).read_bytes());v=run(a.map_root,rd('dorm-paver-bend.json'),rd('dorm-registration.json'),a.dir/'check_dorm_pavers.py')
 if a.check:
  def check(actual, expected, path=()):
   if isinstance(expected, dict):
    assert actual.keys() == expected.keys(), path
    for k, val in expected.items():
     check(actual[k], val, (*path, k))
   elif isinstance(expected, list):
    assert len(actual) == len(expected), path
    for i, val in enumerate(expected):
     check(actual[i], val, (*path, i))
   elif path[0] == 1 and type(expected) is float:
    # An already rejected local minimum is optimizer-sensitive. Keep the
    # original observations, masks, integer counts and selected points exact.
    assert abs(actual - expected) <= 0.025, (path, actual, expected)
   else:
    assert actual == expected, (path, actual, expected)
  check(v, json.loads(a.out.read_bytes())['results'])
 print(json.dumps(v,indent=2))

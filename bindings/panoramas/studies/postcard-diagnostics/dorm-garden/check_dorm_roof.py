"""Ground-camera conditional diagnostic, replays from native pixel observations (no private media needed)."""
import argparse,itertools,json,sys
from pathlib import Path
import numpy as np
def calc(M,d,j):
 sys.path.insert(0,str(M.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray
 from src.bindings.panorama_air import CampusTerrain
 ter=CampusTerrain(M); data=j['results']; rr=data['independent_roof_observations']['roof_front_dark_strip_upper_right'][0];pt=np.array(rr['xyz_m'])
 r=cube_ray(j['ground_dark_strip_observation'],800)
 P=d['plumbs']; tag=lambda a:np.asarray(a).round(5).tolist()
 def n(i,dx0=0.,dx1=0.):
  f,uv0,uv1=P[i]['face'],*P[i]['native_3200'];a,b=[cube_ray({'face':f,'pixel':[p[0]+x,p[1]]},3200) for p,x in [(uv0,dx0),(uv1,dx1)]]
  e=np.cross(a,b);return e/np.linalg.norm(e)
 def attitude(i,k,err=(0,0,0,0)):
  g=np.cross(n(i,*err[:2]),n(k,*err[2:]));g/=np.linalg.norm(g);g*=np.sign(-g[1]);pitch=np.arctan2(g[2],-g[1]);roll=np.arctan2(-g[0],np.hypot(g[1],g[2]));p,ro=np.degrees([pitch,roll]);B=basis([0,0,0,0,p,ro]);assert abs((B@g)[2]-1)<2e-6;return p,ro,g,B@r
 def result(a,b,errs=(0,0,0,0)):
  p,ro,g,v=attitude(a,b,errs);az=np.degrees(np.arctan2(v[0],v[1]));out=[]
  for m in data['avenue_models']:
   for choice in m['choices']:
    xy=np.array(choice['xy_m']);vec=pt[:2]-xy;y=(np.degrees(np.arctan2(*vec))-az)%360;z=pt[2]-np.linalg.norm(vec)*v[2]/np.linalg.norm(v[:2]);out.append([y, z, z-ter(*xy),y-choice['heading_deg']])
  return np.array(out),g,[p,ro]
 def short(l):return [tag(np.min(l,axis=0)),tag(np.max(l,axis=0))]
 out=[]
 for a,b in [[0,1],[2,3]]:
  v,g,p=result(a,b); qs=[]
  for errs in itertools.product([-0.5,.5],repeat=4):qs.extend(result(a,b,errs)[0])
  out.append({'plumb_fit_ids':[P[a]['id'],P[b]['id']],'p_r_deg':tag(p),'four_plumb_departures_deg':tag(np.degrees(np.arcsin(np.clip(np.array([n(i)for i in range(4)])@g,-1,1)))),'metrics_columns':['roof_heading_deg','roof_eye_z_m','implied_eye_above_terrain_m','roof_heading_minus_road_heading_deg'],'range_across_all_six_plan_hypotheses':short(v),'range_including_each_endpoint_plusminus_half_a_native_pixel':short(qs)})
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--companion',type=Path,default=Path('dorm-registration.json'));p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();d=json.loads(a.source.read_bytes());j=json.loads(a.companion.read_bytes());v=calc(a.map_root,d,j)
 if a.check:assert d['results']==v
 print(json.dumps(v,indent=2))

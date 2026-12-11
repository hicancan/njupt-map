"""Reconstruct flags by independent stationary camera pairs, without the source photos."""
import json,argparse,sys,itertools
from pathlib import Path
import numpy as np
def run(M,src):
 sys.path.insert(0,str(M.resolve()))
 from src.bindings.panorama_visual import cube_ray,basis
 P=M/'bindings/panoramas';C=json.loads((P/'ground-visual.json').read_bytes())['scenes'];A='xl_air_nanmen';N='xl_gro_nm';E='xl_gro_nmwai';Q='xl_gro_qizi';C[A]=json.loads((P/'aerial.json').read_bytes())['scenes'][A]
 def cam(i):
  a=C[i];p=np.array([*a['xy_m'],a['z_m']]);B=np.array(a['cube_rdf_to_enu']) if i!=A else basis([0,0,0,a['heading_deg'],0,0]);return p,B
 def v(i,k): return cam(i)[1]@cube_ray({'face':k[0],'pixel':k[1:]},800)
 def tri(s,t,views):
  o,p=cam(s)[0],cam(t)[0];u,w=v(s,views[s]),v(t,views[t]);a,b=np.linalg.lstsq(np.c_[u,-w],p-o,rcond=None)[0];o1,p1=o+a*u,p+b*w
  return (p1+o1)/2,np.linalg.norm(p1-o1)
 def opt_eye(pt,r):
  X=cam(Q)[0];V=v(Q,r);return pt[2]-np.linalg.norm(pt[:2]-X[:2])*V[2]/np.linalg.norm(V[:2])
 def overhead(pt):
  o,B=cam(A);x,y,z=B.T@(pt-o);return np.array([x/y,-z/y])*400+399.5
 rnd=lambda a:np.asarray(a).round(5).tolist()
 out=[];G=[]
 for item in src['observations']:
  name=item['id'];views=item['views'];r={'id':name}
  for s,t in ((N,A),(N,E),(E,A)):
   if s not in views or t not in views:continue
   point,skew=tri(s,t,views);metrics={'xyz_m':rnd(point),'skew_m':rnd(skew)}
   if Q in views:metrics['qizi_implied_eye_m']=rnd(opt_eye(point,views[Q]))
   if A not in (s,t): metrics['aerial_observed_minus_predicted_pixel800']=rnd(np.array(views[A][1:])-overhead(point))
   if A==t and s==N and Q in views:
    zs=[]
    for du,dv in itertools.product([-1,0,1],repeat=2):
     f,x,y=views[A];p,_=tri(s,t,dict(views,**{A:[f,x+du,y+dv]}));zs.append(opt_eye(p,views[Q]))
    metrics['eye_range_for_one_pixel_nadir_pick_uncertainty_m']=rnd([min(zs),max(zs)])
   r[s+'+'+t]=metrics
   if (s,t)==(N,A):G.append(point)
  out.append(r)
 drift=[np.linalg.norm(np.asarray(t)[:2]-np.asarray(b)[:2]) for t,b in zip(G[:3],G[3:])]
 key=N+'+'+A
 return {'triangulations':out,'top_base_xy_same_mast_drift_m':rnd(drift),'same_east_mast_tip_vs_foot_eye_disagreement_m':rnd(abs(out[0][key]['qizi_implied_eye_m']-out[3][key]['qizi_implied_eye_m']))}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();d=json.loads(a.source.read_bytes());r=run(a.map_root,d)
 if a.check:assert d['results']==r
 print(json.dumps(r,indent=2))

"""Match curves on both sides of a camera to independently digitized aerial paving. No images needed."""
import json,argparse,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.interpolate import PchipInterpolator
def calc(M,c,d):
 sys.path.insert(0,str(M.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray
 from src.bindings.panorama_air import CampusTerrain
 from src.map.authored import load_layers,origin_of,project_local
 from shapely.geometry import shape
 T=CampusTerrain(M);gr=load_layers(M,names=('greens','ways','campuses'));origin=origin_of(gr)
 geo={f['properties']['id']:project_local(shape(f['geometry']),origin) for k in ('greens','ways')for f in gr[k]}
 raw=np.array(c['overhead_path_u_v']);st=np.array(c['raw_ortho_x0_y0'])+np.array([.1,-.1])*raw+np.asarray(d['results']['applied_local_registration_xy_m'])
 centre=np.array(geo['仙林/greens/014'].centroid.coords[0]); verts=np.array(geo['仙林/greens/014'].exterior.coords)[:-1];road=np.array(geo['仙林/way/025'].coords)
 X=st[::-1]; spline=PchipInterpolator(X[:,1],X[:,0]);ymin,ymax=X[0,1],X[-1,1]
 # Ground crop pixels are the centre seam between the two offset rows. The precise stone ordinal does not enter.
 radii={s:np.array([cube_ray({'face':s,'pixel':p},800)for p in arr]) for s,arr in c['seam_ground_pixels800'].items()}
 grp=list(radii);D=np.concatenate([radii[g]for g in grp]);N=len(radii['f'])
 # Interpolate DEM across a grid around the path; no extrapolation outside study bounds.
 from scipy.interpolate import RegularGridInterpolator
 xv=np.arange(95,281,1.);yv=np.arange(73,241,1.);xx,yy=np.meshgrid(xv,yv,indexing='ij');surf=RegularGridInterpolator((xv,yv),T(xx,yy),bounds_error=False,fill_value=None)
 def terrain(xy):return surf(np.clip(xy,[xv[0],yv[0]],[xv[-1],yv[-1]]))
 tilt=c['ground_plumb_fits_pitch_roll_deg']
 def solve(pr,model,scope):
  def residual(x,details=False):
   px,py,h,yaw=x;xy=np.array([px,py]);z=terrain(xy)[0]+h;W=D@basis([0,0,0,yaw,*pr]).T
   t=-h/np.minimum(-.006,W[:,2]);t=np.clip(t,0,130)
   if model=='DEM':
    for _ in range(5):
     p=xy+t[:,None]*W[:,:2];ndt=np.clip((terrain(p)-z)/np.minimum(W[:,2],-.006),0,130);t=.3*t+.7*ndt
   P=xy+t[:,None]*W[:,:2];u=np.clip(P[:,1],ymin,ymax);v=spline(u);dxy=np.array([spline.derivative()(u),np.ones(len(u))]).T
   err=(P[:,0]-v)/np.linalg.norm(dxy,axis=1)
   # Out-of-polyline endpoints incur a capped distance penalty. Every accepted solution separately reports all endpoint hits.
   sep=np.abs(P[:,1]-u);r=np.sign(err+1e-15)*np.hypot(err,sep)/np.maximum(t,.1)*57.2957795
   return (r,P,t) if details else r[scope]
  s=c['start'];r=least_squares(residual,s,bounds=([163,132,.3,121],[186,161,4.0,155]),loss='soft_l1',f_scale=.5,x_scale=[4,4,.7,6],max_nfev=90)
  err,P,t=residual(r.x,True);px,py,h,yaw=r.x;xy=r.x[:2];B=basis([0,0,0,yaw,*pr])
  def upix(v):
   V=np.c_[v,np.zeros(len(v))]@B;return (V[:,2]/-V[:,0]+1)*400-.5
  pred=upix(verts-xy)
  rr=upix(np.array([road[-1]-road[0],road[-1]-xy]))
  z=terrain(xy)[0]+h;edges=[]
  # Predicted outer curb's front-most image locus; sign changes remove duplicate backside intersections.
  VS=np.c_[verts,T(verts[:,0],verts[:,1])]-np.r_[xy,z]; uv=VS@B;uv=(np.c_[uv[:,2],uv[:,1]]/-uv[:,0:1]+1)*400-.5
  for u0,v0 in c['front_curb_pixels800']:
   cr=[]
   for p1,p2 in zip(uv,np.roll(uv,-1,axis=0)):
    if (p1[0]-u0)*(p2[0]-u0)<=0 and p2[0]!=p1[0]:cr.append(p1[1]+(p2[1]-p1[1])*(u0-p1[0])/(p2[0]-p1[0]))
   edges.append(round(float(max(cr)-v0),4) if cr else None)
  stat=lambda a:[round(float(np.median(abs(a))),4),round(float(max(abs(a))),4)]
  rnd=lambda a:np.asarray(a).round(4).tolist()
  return {'fit_model':model,'plumb_pitch_roll_deg':pr,'xy_height_above_ground_yaw':rnd(r.x),'eye_project_z_m':round(float(z),4),'fit_jac_rank':int(np.linalg.matrix_rank(r.jac)),'active_bounds':r.active_mask.tolist(),'front_path_med_max_deg':stat(err[:N]),'back_path_med_max_deg':stat(err[N:]),'paver_range_m':rnd([min(t),max(t)]),'outside_digitized_path_count':int(np.sum((P[:,1]<ymin)|(P[:,1]>ymax))),'predicted_plan_rim_u800':rnd([min(pred),max(pred)]),'predicted_avenue_u800_parallel_then_endpoint':rnd(rr),'outer_front_curb_vertical_pixel_errors_native800':edges}
 s0=np.arange(len(D));out=[]
 for pr in tilt:
  for mode in ['DEM','local_horizontal']:
   out.append(solve(pr,mode,s0))
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--companion',type=Path,default=Path('dorm-registration.json'));p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();j=json.loads(a.source.read_bytes());o=calc(a.map_root,j,json.loads(a.companion.read_bytes()))
 if a.check:assert o==j['results']
 print(json.dumps(o,indent=2))

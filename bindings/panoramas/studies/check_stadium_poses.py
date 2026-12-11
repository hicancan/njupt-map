"""Reproduce the two diagnostic-only sports camera studies from manually measured coordinates. Example: python check_stadium_poses.py --root ."""
from pathlib import Path
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
import json
import argparse,sys
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root',type=Path,required=True,help='root of the map repository')
root=parser.parse_args().root.resolve()
sys.path.insert(0,str(root))
OR=json.loads((root/'bindings/panoramas/aerial.json').read_bytes())['origin_easting_northing']
tf=Transformer.from_crs(4326,32650,always_xy=True)
def xy(x,y): e,n=tf.transform(x,y);return e-OR[0],n-OR[1]
def read(l):
 for f in json.loads((root/f'map/layers/{l}.geojson').read_bytes())['features']:
  yield f['properties'],transform(xy,shape(f['geometry']))
"""Image-derived diagnostic only. Local XY and yaw conditional on pitch marking ↔ map rectangle."""
import numpy as np, json
from pathlib import Path
from math import *
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from statistics import median
from hashlib import sha256
# Manual centreline samples on 800-wide cube faces, then refined to the peak cross-line contrast.
circle={'f':[(160,457),(260,450),(460,445),(560,449),(660,456),(740,463)],
        'r':[(60,467),(160,462),(360,464),(460,472),(560,486),(660,503),(740,518)],
        'b':[(60,526),(160,518),(260,512),(360,510),(460,511),(560,516),(660,524),(740,534)],
        'l':[(60,528),(160,508),(260,491),(360,478),(460,470),(560,467),(660,469),(740,472)]}
half={'r':[(260,539),(360,501),(460,463),(560,425)],'f':[(60,468),(160,491),(260,512),(360,535)]}
# Opposite full-size goal feet (centres), not auxiliary small/mobile goals. No goal used to fit.
goals=[('f',626,407),('b',649,404)]
# Whole southern building silhouette held out, separately from goal bearings and markings.
build=[('b',417),('l',128)]
R0=np.array([[1.,0.,0.],[0.,0.,1.],[0.,-1.,0.]])
def camray(f,x,y):
 u=2*(x+.5)/800-1;v=2*(y+.5)/800-1
 z=np.array({'f':[u,v,1.],'r':[1.,v,-u],'b':[-u,v,-1.],'l':[-1.,v,u]}[f]);return z/np.linalg.norm(z)
def basis(v):return Rotation.from_euler('z',-v[3],degrees=True).as_matrix()@R0@Rotation.from_euler('xz',v[4:],degrees=True).as_matrix()
def observations(m):return [(f,x,y,camray(f,x,y)) for f,ps in m.items() for x,y in ps]
cir,lin=observations(circle),observations(half)
features={p['id']:g for p,g in read('sports')}; field=features['仙林/sports/008']
cent=np.array(field.centroid.coords[0]); corners=np.array(field.exterior.coords)[:-1]
N=(corners[0]+corners[1]-corners[2]-corners[3])/2; N/=np.linalg.norm(N)
E=np.array([N[1],-N[0]])
def residual(v,obs,ist,radius):
 B=basis(v); p=np.array(v[:2])-cent
 z=[]
 for f,x,y,ray in obs:
  q=B@ray; az=q[:2]/np.linalg.norm(q[:2]); measured=degrees(atan2(q[2],np.linalg.norm(q[:2])))
  if ist:
   b=p@az; d=b*b+radius*radius-p@p
   if d<=0:return [100]*len(obs)
   rng=-b+sqrt(d)
  else:
   denom=az@N
   if abs(denom)<1e-8:return [100]*len(obs)
   rng=-p@N/denom
  pred=degrees(atan2(-v[2],rng))
  z.append(measured-pred)
 return z

def err(v, f,x,xy,y=400):
 u=basis(v)@camray(f,x,y); d=xy-v[:2]
 return remainder(degrees(atan2(*u[:2])-atan2(*d)),360)
def solve(r):
 init=[*cent,1.6,-29.,0.,0.]
 v=least_squares(lambda v:residual(v,cir,True,r)+residual(v,lin,False,r),init,max_nfev=500,loss='soft_l1',f_scale=.07).x
 c=residual(v,cir,True,r);l=residual(v,lin,False,r); main=[]
 for (f,x,y),tgt in zip(goals,[(corners[0]+corners[1])/2,(corners[2]+corners[3])/2]):main.append(err(v,f,x,tgt,y))
 # Width extremes from entire authored footprint (independent silhouette), expressed in world directions.
 po=next(g for p,g in read('buildings') if p['id']=='仙林/菊苑21栋')
 angles=sorted([remainder(degrees(atan2(*(np.array(pt)-v[:2])))-180.,360.)+180 for pt in po.exterior.coords])
 bform=[]
 for (f,x),ang in zip(build,[min(angles),max(angles)]):
  d=basis(v)@camray(f,x,390); bform.append(remainder(degrees(atan2(*d[:2]))-ang,360))
 def st(data):return {'n':len(data),'median_abs_deg':round(median(map(abs,data)),5),'max_abs_deg':round(max(map(abs,data)),5)}
 return {'ray_fit_xy_m':v[:2].tolist(),'eye_above_flat_pitch_m':v[2], 'yaw_deg':v[3]%360,'pitch_roll_deg':v[4:].tolist(),'paint_circle_radius_assumed_m':r,'fit_circle':st(c),'fit_halfway':st(l),'held_goal_bearings_signed_deg':main,'held_dorm21_extrema_signed_deg':bform,'held_whole_object_horizontal':st(main+bform)}
from src.bindings.panorama_air import CampusTerrain
from scipy.spatial.transform import Rotation
terr=CampusTerrain(root)
def height_check():
 r=solve(9.15); v=np.array([*r['ray_fit_xy_m'],r['eye_above_flat_pitch_m'],r['yaw_deg'],*r['pitch_roll_deg']]);zc=terr(*v[:2])+v[2]
 o=[]
 for (f,x,y),t in zip(goals,[(corners[0]+corners[1])/2,(corners[2]+corners[3])/2]):
  q=basis(v)@camray(f,x,y); distance=np.linalg.norm(t-v[:2]); z=terr(*t)-q[2]/np.linalg.norm(q[:2])*distance
  o.append({'face':f,'range_m':distance,'camera_up_implied_by_terrain_at_goal_foot_m':z,'expected_camera_up_m':zc,'delta_m':z-zc,'pixel_reading':[x,y]})
 return o
pts=np.array(features['仙林/sports/010'].exterior.coords)[:4]
gym=next(g for p,g in read('buildings') if p['id']=='仙林/体育馆(旧馆)')
# Raw pixel indices on 800-wide f (pin at private source; projected flat pitch only).
a=np.array([335,429]); arms=[np.array([6,418]),np.array([499,393])]
flag=np.array([335,388]); far=np.array([26,395])
def angle(u,v):return degrees(atan2(np.linalg.norm(np.cross(u,v)),u@v))
def normalize(x):return x/np.linalg.norm(x)
def makefit(h):
 def diag(v,det=False):
  p=np.array([v[0],v[1],h]);B=basis(np.array([*p,v[2],v[3],v[4]]))
  rr=lambda a:normalize(B@camray('f',*a))
  d=normalize(np.r_[pts[2],0]-p)
  # Tangent-plane residuals of corner direction.
  r0=rr(a)-d
  normals=[]
  for ax,T in zip(arms,[pts[1],pts[3]]):
   norm=normalize(np.cross(rr(a),rr(ax)))
   normals.append(degrees(asin(np.clip(norm@normalize(np.r_[T-pts[2],0]),-1,1))))
  upnormal=normalize(np.cross(rr(a),rr(flag)))
  r=[*list(np.degrees(r0)),*normals,degrees(asin(np.clip(upnormal[2],-1,1)))]
  q=rr(far);t=normalize(np.r_[(pts[0]+pts[1])/2,0]-p)
  if det:return p,B,r,[degrees(atan2(q[0],q[1])-atan2(t[0],t[1])),degrees(asin(q[2])-asin(t[2]))]
  return r
 opt=least_squares(diag,[-163.,503.,30.,0.,0.],bounds=([-230,450,-50,-10,-10],[-100,540,80,10,10]),xtol=1e-12)
 p,B,fit,farcheck=diag(opt.x,True)
 az=lambda q:degrees(atan2(q[0],q[1]))
 obs=[az(B@camray('f',690,355)),az(B@camray('r',302,350))]
 pred=[az(np.array(t)-p[:2]) for t in gym.exterior.coords];pred=[min(pred),max(pred)]
 return {'eye_above_flat_turf_m':h,'xy_m':list(p[:2]),'front_grid_yaw_deg':opt.x[2]%360,'pitch_roll_deg':list(opt.x[3:]),'corner_angular_3components_deg':fit[:3],'arms_cross_plane_deg':fit[3:5],'flag_plumb_plane_deg':fit[5],'held_far_full_size_goal_az_el_signed_deg':farcheck,'held_gym_extrema_obs_deg':obs,'held_gym_map_extrema_deg':pred,'held_gym_edge_signed_deg':[remainder(o-q,360) for o,q in zip(obs,pred)]}

if __name__=='__main__':
 reference=json.loads(Path(__file__).with_name('stadium-pose-diagnostics.json').read_text())
 measured={'south_fit':[solve(r) for r in (8.5,9.15,10)], 'south_height_checks':height_check(),'north_fit':[makefit(h) for h in (1.25,1.50,1.75,2)]}
 def compare(a,b):
  if isinstance(a,dict):
   if set(a)!=set(b): raise ValueError('result schema changed')
   for k in a: compare(a[k],b[k])
  elif isinstance(a,(tuple,list)):
   if len(a)!=len(b): raise ValueError('result shape changed')
   for x,y in zip(a,b):compare(x,y)
  elif isinstance(a,(float,np.float64)):
   if not np.isclose(a,b,atol=2e-4,rtol=0):raise ValueError(f'diagnostic differs: {a} / {b}')
  elif a!=b:raise ValueError('result differs')
 for k,v in measured.items():compare(v,reference[k])
 print('Both diagnostics reproduced. Neither camera passes the independent release checks.')

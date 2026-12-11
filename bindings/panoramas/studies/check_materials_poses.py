"""Reproduce historical materials-building diagnostics; no imagery or network needed."""
from math import atan2, degrees, radians, sin, cos, hypot, remainder
from pathlib import Path
import argparse, sys, json
import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import shape,Point
from shapely.ops import transform
from pyproj import Transformer
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root', required=True,type=Path)
parser.add_argument('--emit',action='store_true',help='print computed measurements')
args=parser.parse_args(); root=args.root.resolve(); sys.path.insert(0,str(root))
from src.bindings.panorama_air import CampusTerrain
terr=CampusTerrain(root)
org=json.loads((root/'bindings/panoramas/aerial.json').read_bytes())['origin_easting_northing']
tf=Transformer.from_crs(4326,32650,always_xy=True)
def xy(x,y):e,n=tf.transform(x,y);return e-org[0],n-org[1]
def geos(layer):
 for f in json.loads((root/('map/layers/'+layer+'.geojson')).read_bytes())['features']:
  yield f['properties'],transform(xy,shape(f['geometry']))
bld={p['id']:(p,g) for p,g in geos('buildings')}; ps,b=bld['仙林/教5']; V=np.array(b.exterior.coords)
ways={p['id']:g for p,g in geos('ways')}
def az(d):return degrees(atan2(*d))
def wrap(d):return remainder(d,360.)
def cam(f,x,y):
 u=(x-399.5)/400.;v=(y-399.5)/400.
 # ENU body-aligned frame E=right, N=front, U=up.
 return np.array({'f':[u,1.,-v],'r':[1.,-u,-v],'l':[-1.,u,-v],'b':[-u,-1.,-v]}[f])
def dir_cam(f,x,y):q=cam(f,x,y);return az(q[:2]),degrees(atan2(q[2],np.linalg.norm(q[:2])))
def crosspoint(a,b):
 l=lambda p:np.cross([*p[0],1.],[*p[1],1.]);q=np.cross(l(a),l(b));return q[:2]/q[2]
def grade_diag(v,gid,f,x,y,pitch=0.):
 p=V[gid];al=dir_cam(f,x,y)[1]+pitch; rng=np.linalg.norm(p-v[:2]); up=terr(*p)+ps['height_m']-rng*np.tan(radians(al))
 return {'distance_m':rng,'eave_elevation_deg_observed_level_assumption':al,'model_roof_proxy_m':ps['height_m'],'implied_eye_above_world_grade_m':up-terr(*v[:2])}
# Day: image at left of cube shows the set-back east wing, 2 corners of north-proud block;
# north-facing authored north edge is slightly nonparallel with inset. Half-ray measurements are from wall below eaves, not overhang tips.
D=[('f',68,345,1),('l',300,350,0),('l',156,345,13)]
def day_fit():
 def residual(v):return [wrap(dir_cam(f,x,y)[0]+v[2]-az(V[i]-v[:2])) for f,x,y,i in D]
 opt=least_squares(residual,[-120,-300,250.])
 v=opt.x
 # Three independent silhouette blobs in the front face; do not give object IDs on proximity alone.
 held=[]
 for x in (477,522,576):
  obs=(dir_cam('f',x,335)[0]+v[2])%360
  seen=[]
  for layer in ('buildings','context_buildings'):
   for prop,geom in geos(layer):
    if not (30<geom.distance(Point(*v[:2]))<600) or geom.geom_type!='Polygon':continue
    ds=[wrap(az(np.array(p)-v[:2])-obs) for p in geom.exterior.coords]
    if max(ds)-min(ds)<120 and min(ds)<=0<=max(ds):seen.append(prop['id'])
  held.append({'face':'f','u':x,'grid_bearing':obs,'compatible_local_polygons_nonunique':seen})
 heights=[grade_diag(v,i,f,x,y) for f,x,y,i in [('f',68,232,1),('l',300,250,0),('l',156,300,13)]]
 return {'xy_m':list(v[:2]),'grid_front_yaw_deg':v[2]%360,'fit_resid_deg':residual(v),'whole_tower_ambiguity':held,'three_same_building_eave_proxies':heights}
# Junction: two alternatives. The two forward curbs give a direction, not a range.
curbs=[[(0,504),(194,454)],[(610,456),(799,505)]]
vp=crosspoint(*curbs)
def junc_fit(k):
 a=np.array(ways['仙林/way/'+k].coords)[:2];unit=a[1]-a[0];unit/=np.linalg.norm(unit)
 roadaz=az(unit);yaw=roadaz-dir_cam('f',*vp)[0]
 # Centerline explains forward yellow stripe, intentionally only a prior.
 target_yaw=(yaw+dir_cam('r',365,350)[0])%360
 z=radians(target_yaw);nm=np.array([cos(z),-sin(z)])
 t=((V[1]-a[0])@nm)/(unit@nm);p=a[0]+t*unit;v=[*p,yaw]
 # Archived roof envelope height is NOT a surveyed mark and never an independently validated camera elevation.
 ht=grade_diag(v,1,'r',365,297,-dir_cam('f',*vp)[1])
 # Roof contact at the foot of the eave is not assumed visible; terrain-bound height tested as a hypothesis.
 rng=ht['distance_m']; camera_up=terr(*p)+1.6
 model_el=degrees(atan2(terr(*V[1])+ps['height_m']-camera_up,rng))
 return {'candidate_road_id':'仙林/way/'+k,'straight_segment_start':list(a[0]),'front_curbs_vp_f_uv800':list(vp),'along_straight_road_from_west_junction_m':t,'xy_m':list(p),'front_yaw_deg':yaw%360,'roof_elevation_residual_deg_camera_eye_assumed_1p6':ht['eave_elevation_deg_observed_level_assumption']-model_el,'same_building_proxy':ht}
def output():
 return {'identity_separation_m':b.centroid.distance(bld['仙林/材料科学与工程学院-新大楼'][1].centroid),'day_three_ray_candidate':day_fit(),'road_two_candidates':[junc_fit('001'),junc_fit('076')]}
if __name__=='__main__':
 result=output()
 if args.emit:print(json.dumps(result,ensure_ascii=False,indent=2))
 else:
  saved=json.loads(Path(__file__).with_name('historic-materials-diagnostics.json').read_text())['numerical_results']
  def compare(a,b):
   if isinstance(a,dict):
    assert a.keys()==b.keys()
    for k in a:compare(a[k],b[k])
   elif isinstance(a,(list,tuple)):
    assert len(a)==len(b)
    for x,y in zip(a,b):compare(x,y)
   elif isinstance(a,(int,float,np.float64)):assert np.isclose(a,b,atol=1e-4,rtol=0),(a,b)
   else:assert a==b
  compare(result,saved)
  print('Reproduced both diagnostic-only hypotheses; neither publishes a camera.')

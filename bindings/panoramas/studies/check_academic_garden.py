"""Recompute two withheld academic-garden pose studies (requires source map, not photographs)."""
import argparse, json
from pathlib import Path
import sys
import numpy as np
from scipy.optimize import least_squares
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',type=Path,required=True);p.add_argument('--emit',action='store_true');args=p.parse_args()
root=args.root.resolve();sys.path.insert(0,str(root))
from src.bindings.panorama_air import CampusTerrain
terrain=CampusTerrain(root)
org=json.loads((root/'bindings/panoramas/aerial.json').read_bytes())['origin_easting_northing']
tf=Transformer.from_crs(4326,32650,always_xy=True)
def local(x,y):
 e,n=tf.transform(x,y);return e-org[0],n-org[1]
def index(layer):
 return {f['properties']['id']:(f['properties'],transform(local,shape(f['geometry']))) for f in json.loads((root/f'map/layers/{layer}.geojson').read_bytes())['features']}
build=index('buildings');ways=index('ways');doors=index('entrances')
comp='仙林/计算机学院、软件学院、网络空间安全学院';ic='仙林/集成电路科学与工程学院';arts='仙林/文科楼'
road=ways['仙林/way/136'][1]; R=np.asarray(road.coords);rseg=R[6]-R[5]
def V(b,k):return np.array(build[b][1].exterior.coords[k])
def a(vec):return np.degrees(np.arctan2(vec[0],vec[1]))
def wrap(x):return (x+180)%360-180
def uv(face,u,v):
 # Pixel samples are stated at 520-square scaling; optical center = 259.5.
 u=(u-259.5)/260;v=(v-259.5)/260
 return {'f':0,'r':90,'b':180,'l':-90}[face]+np.degrees(np.arctan(u)),np.degrees(np.arctan2(-v,(1+u*u)**.5))
def site(train,additional,held,heights,init):
 def residual(q):
  return [wrap(a(V(comp,k)-q[:2])-q[2]-uv(f,u,259.5)[0]) for k,f,u in train]+[wrap(a(vec)-q[2]-uv(f,u,259.5)[0]) for vec,f,u in additional]
 q=least_squares(residual,init).x;rr=residual(q);hh={}
 for name,point,f,u in held:hh[name]=wrap(a(point-q[:2])-q[2]-uv(f,u,259.5)[0])
 zs={}
 for name,b,k,face,u,v in heights:
  xy=V(b,k);alpha=uv(face,u,v)[1];rng=np.linalg.norm(q[:2]-xy)
  z=terrain(*xy)+build[b][0]['height_m']-rng*np.tan(np.radians(alpha))-terrain(*q[:2])
  zs[name]={'range_m':rng,'observed_elevation_if_cube_level_deg':alpha,'implied_camera_height_above_terrain_m':z}
 return {'diagnostic_xy_grid_m':list(q[:2]),'diagnostic_front_grid_yaw_deg':q[2]%360,'fit_residual_deg':rr,
  'whole_second_building_bearing_residual_deg':hh,'held_abs_median_deg':np.median(np.abs(list(hh.values()))),'held_abs_max_deg':np.max(np.abs(list(hh.values()))),
  'two_eave_height_cross_checks_level_cube_only':zs,'eye_height_span_m':np.ptp([z['implied_camera_height_above_terrain_m'] for z in zs.values()]),'distance_to_mapped_road_axis_m':road.distance(Point(*q[:2]))}
garden=site([(1,'f',84),(2,'f',117),(3,'f',400),(4,'f',463)],[],[
 ('arts_far_end_v5',V(arts,5),'r',64),('arts_near_signed_corner_v6',V(arts,6),'r',355)],[
 ('computer_south_inner_eave_v2',comp,2,'f',117,197),('computer_north_inner_eave_v3',comp,3,'f',400,178)],[-169,128,-72])
west=site([(0,'l',448),(1,'f',136),(2,'f',218)],[(rseg,'f',254)],[
 ('ic_door01',np.asarray(doors[ic+'/entrance/01'][1].coords[0]),'r',265),('ic_near_northwest_corner_v0',V(ic,0),'b',37),('ic_northeast_corner_v3',V(ic,3),'f',334)],[
 ('computer_signed_outer_eave_v0',comp,0,'l',452,80),('computer_signed_inner_eave_v1',comp,1,'f',143,36)],[-298,63,60])
result={'xl_gro_xkljsj':garden,'xl_gro_xklxc':west}
if args.emit:print(json.dumps(result,ensure_ascii=False,indent=2))
else:
 fixed=json.loads(Path(__file__).with_name('academic-garden-diagnostics.json').read_text())['numerical_results']
 def check(a,b):
  if isinstance(a,dict):
   assert a.keys()==b.keys()
   for k in a:check(a[k],b[k])
  elif isinstance(a,list):
   assert len(a)==len(b)
   for x,y in zip(a,b):check(x,y)
  else:assert np.isclose(a,b,rtol=0,atol=.0001),(a,b)
 check(result,fixed); assert all(v['held_abs_max_deg']>5 for v in result.values());print('Reproduced two diagnostic-only poses, including object holdouts and eave height checks.')

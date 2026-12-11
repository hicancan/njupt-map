"""Dorm garden: diagnostic from observed paving and traffic island. No hidden references needed."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
from shapely.geometry import shape,LineString

def calculate(M,c):
 sys.path.insert(0,str(M.resolve()))
 from src.map.authored import load_layers,origin_of,project_local
 l=load_layers(M,names=('campuses','greens','ways','buildings'));o=origin_of(l)
 g={r['properties']['id']:project_local(shape(r['geometry']),o) for t in ('greens','ways') for r in l[t]}
 a=c['world_ties']; G=g['仙林/greens/014']; X=np.asarray(G.exterior.coords); C=np.array(G.centroid.coords[0]); x0,y0,m=a['ortho_x0_y0_mpp']
 def ort(p):return np.array([x0,y0])+np.array(p)*np.array([m,-m])
 raw=ort(a['island_centroid_ortho_px']);shift=C-raw
 path=LineString(ort(a['paver_centerline_ortho_px'])+shift)
 atan=lambda y,x:np.degrees(np.arctan2(y,x))
 def wrap(a):return (a+180)%360-180
 def bearing(v):return atan(*np.transpose(v))
 def cam(d):return np.asarray(path.interpolate(d).coords[0])
 def lim(p):
  v=bearing(X-p);ph=bearing(C-p);b=wrap(v-ph)
  return np.array([ph+b.min(),ph+b.max()])
 def ang(u):return np.degrees(np.arctan((np.array(u)-399.5)/400))
 def solve(u):
  obs=ang(u)
  def err(d):return float(np.diff(lim(cam(d)))[0]-np.diff(obs)[0])
  ds=np.arange(0,path.length+.2,.15); ds=ds[ds<=path.length];ans=[]
  for d,e in zip(ds,ds[1:]):
   if err(d)*err(e)>=0:continue
   s=brentq(err,d,e);p=cam(s); h=(np.mean(lim(p)-obs)+90)%360
   tangent=bearing(cam(min(s+5,path.length))-cam(max(s-5,0)))
   gfront=c['held_paving_signed_az_deg'];fres=wrap(tangent-h-np.mean(gfront))
   ans.append(dict(chainage_m=round(s,3),xy_m=p.round(3).tolist(),heading_deg=round(h,3),paving_tangent_grid_deg=round(tangent,3),estimated_front_tangent_error_deg=round(fres,3)))
  return ans
 us=c['island_l_face_u_range'];sel=solve(np.mean(us,axis=1));sensitivity=[dict(ul=i,ur=j,solutions=solve([i,j])) for i in us[0] for j in us[1]]
 road=np.asarray(g['仙林/way/025'].coords)
 delta=bearing(road[-1]-road[0]); center=np.mean(ang(np.mean(us,axis=1)))
 def avenue(pixel,mode):
  delta_image=ang(pixel)-center
  def residual(s):
   P=cam(s);az=delta if mode=='parallel_direction' else bearing(road[-1]-P); return wrap(az-bearing(C-P)-delta_image)
  ds=np.linspace(0,path.length,500);roots=[]
  for i,j in zip(ds,ds[1:]):
   if residual(i)*residual(j)>=0:continue
   t=brentq(residual,i,j);P=cam(t);yawb=bearing(C-P)-center+90
   limits=lim(P); pred=np.tan(np.deg2rad(wrap(limits-yawb+90)))*400+399.5
   roots.append(dict(s_m=round(t,2),xy_m=P.round(3).tolist(),heading_deg=round(yawb%360,3),
                     island_extreme_u_predicted=pred.round(2).tolist(),island_midpick_u_residual=(pred-np.mean(us,axis=1)).round(2).tolist(),
                     paver_vs_front_deg=round(wrap(bearing(cam(min(t+5,path.length))-cam(max(t-5,0)))-yawb-np.mean(c['held_paving_signed_az_deg'])),3)))
  return roots
 avs=[dict(road_model=md,pixel=u,choices=avenue(u,md)) for md in ['parallel_direction','last_authored_road_vertex'] for u in c['l_face_avenue_corridor_u']]
 from itertools import combinations
 from src.bindings.panorama_visual import basis,cube_ray
 from shapely.geometry import Point
 air=json.loads((M/'bindings/panoramas/aerial.json').read_text())['scenes']
 def tri(rows):
  O=[];D=[]
  for r in rows:
   a=air[r['scene']]; O.append(np.r_[a['xy_m'],a['z_m']]);D.append(basis([0,0,0,a['heading_deg'],0,0])@cube_ray(r,800))
  out=[]
  for i,j in combinations(range(len(O)),2):
   t=np.linalg.lstsq(np.stack([D[i],-D[j]],axis=1),O[j]-O[i],rcond=None)[0];E=np.array([O[i],O[j]])+t[:,None]*np.array([D[i],D[j]]);P=E.mean(axis=0); dist=lambda f:project_local(shape(f['geometry']),o).distance(Point(P[:2]))
   nearest=min(l['buildings'],key=dist);k=({0,1,2}-{i,j}).pop()
   out.append(dict(stations=[rows[i]['scene'],rows[j]['scene']],xyz_m=P.round(4).tolist(),pair_skew_m=round(np.linalg.norm(E[0]-E[1]),4),nearest_authored_building=nearest['properties']['id'],distance_to_its_footprint_m=round(dist(nearest),4),other_station_ray_miss_m=round(np.linalg.norm(np.cross(P-O[k],D[k])),4) if len(O)==3 else None))
  return out
 return dict(independent_roof_observations={k:tri(v) for k,v in c['static_roof_checks'].items()},avenue_models=avs,road_axis_grid_deg=round(delta,3),map_island_centroid_xy_m=C.round(3).tolist(),aerial_island_centroid_xy_m=raw.round(3).tolist(),applied_local_registration_xy_m=shift.round(3).tolist(),aerial_registered_rim_radii_m=np.linalg.norm(ort(a['rim_aerial_px'])-raw,axis=1).round(3).tolist(),mapped_rim_radii_range_m=[round(np.linalg.norm(X-C,axis=1).min(),3),round(np.linalg.norm(X-C,axis=1).max(),3)],island_paver_solutions=sel,pick_uncertainty=sensitivity)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();data=json.loads(a.source.read_text());out=calculate(a.map_root,data)
 if a.check:assert out==data['results']
 print(json.dumps(out,ensure_ascii=False,indent=2))

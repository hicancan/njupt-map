"""Check partial attitude and apparent vertical scale. Inputs are numeric; no private photos needed."""
import sys,json,argparse
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import shape,LineString

def run(M,c):
 sys.path.insert(0,str(M.resolve()))
 from src.map.authored import load_layers,origin_of,project_local
 from src.bindings.panorama_air import CampusTerrain
 from src.bindings.panorama_visual import basis,cube_ray
 l=load_layers(M,names=('campuses','buildings','ways'));o=origin_of(l)
 g={f['properties']['id']:project_local(shape(f['geometry']),o) for k in ('buildings','ways') for f in l[k]}
 V=np.asarray(g['仙林/教2'].exterior.coords);axis=V[13]-V[12];axis/=np.linalg.norm(axis);G=np.r_[axis,0.]
 # Target facade axis sign: look west along decreasing grid x.
 G*=np.sign(-G[0])
 def ray(f,p):return cube_ray({'face':f,'pixel':p},800)
 def n(f,p):
  x=np.cross(*[ray(f,q) for q in p]);return x/np.linalg.norm(x)
 N=np.array([n(r['face'],r['pixels']) for r in c['vertical_objects']]);nfit=N[0];terra=CampusTerrain(M)
 def line(x,y,m,w):return np.array([-m,1.,y-m*x])
 curves=list(map(lambda a:line(*a),c['teaching2_cornices']));A=np.array(curves)
 R=[]
 for k in [2,3,4]:
  Vp=np.linalg.lstsq(A[:k,:2]/np.hypot(A[:k,0],1)[:,None],A[:k,2]/np.hypot(A[:k,0],1),rcond=None)[0]
  sight=ray('b',Vp); up=np.cross(sight,nfit);up/=np.linalg.norm(up);up*=np.sign(-up[1])
  p=least_squares(lambda p:np.r_[basis([0,0,0,*p])@up-[0,0,1],basis([0,0,0,*p])@sight-G],x0=[87,3,0]).x;B=basis([0,0,0,*p]);signed=np.rad2deg(np.arcsin(np.clip(N@up,-1,1)))
  roof=V[12]; path=g['仙林/way/039']; pitch_cube=B@ray('b',c['teaching2_roof_proxy_uv']);clip=LineString([roof,roof-400*pitch_cube[:2]]).intersection(path);XY=np.array(clip.coords[0]);grade=float(terra(*roof));dist=np.linalg.norm(roof-XY)
  def ht(uv):
   w=B@ray('b',uv);return dist*w[2]/np.linalg.norm(w[:2])
  roof_offset=ht(c['teaching2_roof_proxy_uv']);floors=[ht([c['teaching2_roof_proxy_uv'][0],j]) for j in c['teaching2_grade_band_v_interval']];incl=[round(roof_offset-j,3) for j in floors]
  R.append(dict(cornices=k,vanishing_px=Vp.round(4).tolist(),heading_pitch_roll_deg=p.round(4).tolist(),plumb_signed_departure_deg=signed.round(4).tolist(),conditional_xy_m=XY.round(3).tolist(),range_to_mapped_corner_m=round(dist,3),conditional_grade_band_eye_project_z_m=[round(grade-j,3) for j in floors],inferred_wall_eave_height_range_m=incl,authored_upper_form_m=18.6,apparent_vs_authored_height_m=[round(x-18.6,3) for x in incl]))
 return R
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();j=json.loads(a.source.read_text());out=run(a.map_root,j)
 if a.check:assert out==j['results']
 print(json.dumps(out,indent=2))

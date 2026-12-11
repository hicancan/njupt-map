from pathlib import Path
import json, sys, numpy as np
import argparse,hashlib
from scipy.optimize import least_squares
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from math import degrees,asin
cli=argparse.ArgumentParser();cli.add_argument('--root',type=Path,required=True);cli.add_argument('--emit',action='store_true');opts=cli.parse_args();R=opts.root.resolve();sys.path.insert(0,str(R))
from src.bindings.panorama_visual import basis,cube_ray,plumb_basis
from src.bindings.panorama_air import CampusTerrain
T=CampusTerrain(R)
org=json.load(open(R/'bindings/panoramas/aerial.json'))['origin_easting_northing'];tf=Transformer.from_crs(4326,32650,always_xy=True)
def local(x,y):a,b=tf.transform(x,y);return a-org[0],b-org[1]
m={f['properties']['id']:np.array(transform(local,shape(f['geometry'])).exterior.coords) for f in json.load(open(R/'map/layers/buildings.geojson'))['features'] if f['geometry']['type']=='Polygon'}
G=m['仙林/地理与生物信息学院'];E=m['仙林/电子与光学工程学院、柔性材料(未来技术)学院'];A=m['仙林/自动化学院、人工智能学院']
ray=lambda f,u,v:cube_ray({'face':f,'pixel':[u,v]},800);az=lambda v:np.degrees(np.arctan2(v[0],v[1]));wrap=lambda d:(d+180)%360-180
pr,perr=plumb_basis([dict(face=f,pixels=[p,q],role=r) for f,p,q,r in [('f',[229,300],[234,450],'fit'),('f',[563,240],[572,520],'fit'),('b',[223,100],[220,205],'holdout'),('r',[578,235],[577,255],'holdout')]],800)
s=basis([0,0,0,0,*pr]);
# Cross-plane of the physical cornice and the independently estimated up vector gives a local horizontal tangent.
gc=np.cross(s@ray('b',80,73),s@ray('b',600,98));tangent=np.cross(gc,[0,0,1]);along=(az(G[1]-G[0])-az(tangent))%180

controls=[('geo v0 eave end',G[0],'b',52,200),('geo v1 side-end',G[1],'l',68,338),('electronic far outline v5',E[5],'r',366,279)]
held=[('automation back end v1',A[1],'r',474,300),('automation near v2',A[2],'r',559,214),('automation near v3',A[3],'r',758,211)]
def diff(q,item):
 _,pt,f,u,v=item
 return wrap(az(pt-q[:2])-q[2]-az(s@ray(f,u,v)))
def rr(q):return [diff(q,item)for item in controls]+[wrap(along-q[2])]
q=least_squares(rr,[-161.,11.,153.]).x
def r4(a):return np.round(a,4).tolist()
ind=[diff(q,h) for h in held]
B=basis([0,0,0,q[2],*pr])
def eave(pt,u,v):
    rr=B@ray('r',u,v);rng=np.linalg.norm(pt-q[:2]);return round(float(T(*pt)+22.2-rr[2]/np.linalg.norm(rr[:2])*rng-T(*q[:2])),4)
P=json.loads((R/'bindings/panoramas/aerial.json').read_bytes())['scenes'];amb={}
for key,f in [('xl_air_dssd','r'),('xl_air_xuekelou','f')]:
    pose=P[key]; O=np.r_[pose['xy_m'],pose['z_m']];rot=basis([0,0,0,pose['heading_deg'],0,0]); uv=[]
    for d in [0,10,20,30]:
        xy=q[:2]+d*np.array([np.sin(np.radians(q[2])),np.cos(np.radians(q[2]))]); x,y,z=(np.r_[xy,T(*xy)+3.8]-O)@rot
        # Sensitivity illustration 3.8m above terrain, NOT measured roof height.
        a,b=(x/z,y/z) if f=='f' else(-z/x,y/x)
        uv.append(np.rint((np.array([a,b])+1)*1280-.5).astype(int).tolist())
    amb[key+'/'+f]=uv
out=dict(candidate_xy_m=r4(q[:2]),front_grid_deg=r4(q[2]),pitch_roll_deg=r4(pr),plumb_independent_deg=r4(perr),cornice_direction_yaw_deg=r4(along),fit_signed_deg=r4(rr(q)),held_three_automation_bearings_signed_deg=r4(ind),holdout_abs_median_max_deg=[r4(np.median(np.abs(ind))),r4(np.max(np.abs(ind)))],held_rms_deg=r4(np.sqrt(np.mean(np.square(ind)))),camera_height_above_grade_from_near_automation_eaves_m=[eave(A[2],559,214),eave(A[3],758,211)],projected_pergola_diagnostic_uv_by_0_10_20_30m=amb)
if opts.emit:print(json.dumps(out,ensure_ascii=False,indent=2))
else:
    data=json.loads(Path(__file__).with_name('academic-corridor-card.json').read_bytes());assert out==data['results'];print('Reproduced horizontal long-corridor candidate, whole-building check, two roof proxies and aerial occlusion projection.')

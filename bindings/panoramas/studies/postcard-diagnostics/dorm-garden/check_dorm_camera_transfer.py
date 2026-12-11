"""Apply the exact same ground/roof pixels to two explicitly named aerial calibrations."""
import argparse,hashlib,itertools,json,sys,copy
from pathlib import Path
import numpy as np
from shapely.geometry import Point,shape
from check_dorm_roof import calc
def run(M,j,d):
 sys.path.insert(0,str(M.resolve()))
 from src.bindings.panorama_visual import basis,cube_ray
 from src.map.authored import load_layers,origin_of,project_local
 p=M/'bindings/panoramas';l=load_layers(M,names=('buildings','campuses'));o=origin_of(l);sources={}
 a=json.loads((p/'aerial.json').read_bytes())['scenes']; ds=json.loads((p/'studies/dingshan-postcard.json').read_bytes())['binding']
 for f in ['aerial.json','studies/dingshan-postcard.json']:sources[f]=hashlib.sha256((p/f).read_bytes()).hexdigest()
 out={}
 for label,use_new in [('aerial_heading_only',False),('accepted_dingshan_six_axis',True)]:
  cams=copy.deepcopy(a)
  if use_new:cams['xl_air_dssd']=ds
  controls={}
  for group,R in j['static_roof_checks'].items():
   rows=[]
   for item in R:
    c=cams[item['scene']]; B=np.asarray(c.get('cube_rdf_to_enu',basis([0,0,0,c['heading_deg'],0,0])));rows.append((np.r_[c['xy_m'],c['z_m']],B@cube_ray(item,800)))
   checks=[]
   for i,k in itertools.combinations(range(len(rows)),2):
    a1,v1=rows[i];a2,v2=rows[k];s,t=np.linalg.lstsq(np.c_[v1,-v2],a2-a1,rcond=None)[0];b1,b2=a1+s*v1,a2+t*v2;P=(b1+b2)/2;dist=lambda f:project_local(shape(f['geometry']),o).distance(Point(P[:2]));f=min(l['buildings'],key=dist)
    checks.append({'pair':[R[h]['scene']for h in (i,k)],'xyz_m':np.round(P,6).tolist(),'skew_m':round(np.linalg.norm(b2-b1),5),'nearest_authored':f['properties']['id'],'distance_to_nearest_footprint_m':round(dist(f),5),'independent_station_miss_m':[round(np.linalg.norm(np.cross(P-o1,v)),5)for h,(o1,v)in enumerate(rows)if h not in (i,k)]})
   controls[group]=checks
  j2=copy.deepcopy(j);j2['results']['independent_roof_observations']=controls
  ground=calc(M,d,j2)
  out[label]={'source_controls_unchanged':True,'triangulations':controls,'conditional_ground_pose_plumb_groups':ground}
 return {'map_source_sha256':sources,'runs':out}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--dir',type=Path,default=Path('.'));p.add_argument('--map-root',type=Path,default=Path('../njupt-map'));p.add_argument('--check',action='store_true');a=p.parse_args();rd=lambda x:json.loads(x.read_bytes());r=run(a.map_root,rd(a.dir/'dorm-registration.json'),rd(a.dir/'dorm-roof-grade.json'))
 if a.check:assert r==rd(a.source)['results']
 print(json.dumps(r,indent=2,ensure_ascii=False))

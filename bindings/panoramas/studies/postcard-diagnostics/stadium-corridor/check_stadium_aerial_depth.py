"""Reconstruct old main-stand roof and turf corners in three independent aerial images.
Returns diagnostic data. No mutable pose, no imagery/credentials needed."""
from pathlib import Path
import argparse,hashlib,json,sys
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--emit',action='store_true');a=p.parse_args();R=a.root.resolve()
sys.path.insert(0,str(R))
from src.bindings.panorama_visual import basis,cube_ray
from src.bindings.panorama_air import CampusTerrain
ap=R/'bindings/panoramas/aerial.json';As=json.loads(ap.read_bytes())['scenes'];T=CampusTerrain(R)
views=[('xl_air_xuekelou','l'),('xl_air_dssd','b'),('xl_air_suseq','r')]
# Endpoints of *outer turf colour boundary*, not inner white paint; lower/upper roof tips are not wall-foot ties.
targets={'west_stand_north_outer_roof_tip':[(1148,1497),(740,1410),(649,1521)],'west_stand_south_outer_roof_tip':[(1372,1532),(787,1437),(463,1592)],
'southwest_outer_green_turf_transition':[(1477,1555),(902,1463),(559,1635)],'southeast_outer_green_turf_transition':[(1578,1525),(1084,1449),(781,1645)]}
def rd(q):return np.round(q,4).tolist()
def run():
 result={}
 for key,uv in targets.items():
  origins=[];projections=[]
  for (k,f),xy in zip(views,uv):
   pose=As[k];eye=np.r_[pose['xy_m'],pose['z_m']];rot=basis([0,0,0,pose['heading_deg'],0,0]);v=rot@cube_ray(dict(face=f,pixel=xy),2560)
   origins.append(eye);projections.append(np.eye(3)-np.outer(v,v))
  def calc(sel):
   pos=np.linalg.lstsq(np.concatenate([projections[i] for i in sel]),np.concatenate([projections[i]@origins[i] for i in sel]),rcond=None)[0]
   return dict(xyz_enu_m=rd(pos),above_authored_terrain_m=round(float(pos[2]-T(*pos[:2])),4),perpendicular_miss_three_rays_m=rd([np.linalg.norm(proj@(pos-o)) for proj,o in zip(projections,origins)]))
  result[key]=dict(pixels=uv,fit_xuekelou_suseq_check_dssd=calc([0,2]),alternative_xuekelou_dssd=calc([0,1]),alternative_dssd_suseq=calc([1,2]),all_three_diagnostic_only=calc([0,1,2]))
 return result
computed=run()
if a.emit:print(json.dumps(computed,indent=2))
else:
 data=json.loads(Path(__file__).with_name('stadium-aerial-depth.json').read_text());assert json.loads(json.dumps(computed))==data['results'];assert hashlib.sha256(ap.read_bytes()).hexdigest()==data['aerial_poses_sha256'];print('Reproduced two independently withheld roof and two ground comparisons; no camera approval.')

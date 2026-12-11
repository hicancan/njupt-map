"""Six-axis Dingshan postcard fit. All output paths must be explicit/private for imagery.
python dingshan.py --root path/to/njupt-map --faces private/xl_air_dssd --output result.json --crop private/leveled.png
The 14 old picks are read from the original oblique evidence, never from the caption solution."""
import argparse,json,sys,hashlib,math,itertools
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--faces',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--crop',type=Path,required=True);a=p.parse_args();R=a.root;sys.path.insert(0,str(R))
from src.map.authored import WGS_TO_M,load_layers
from src.bindings.panorama_air import CampusTerrain
from src.bindings.panorama_visual import cube_ray,basis,project_fit
from src.world.review.camera import recipe,crop,sha
sid='xl_air_dssd'; tr=CampusTerrain(R); folder=R/'bindings/panoramas';ff=folder/'oblique'/f'{sid}.json'; points=json.loads(ff.read_bytes())['points'][:]; buildings={x['properties']['id']:x for x in load_layers(R,['buildings'])['buildings']};extra=[]
# Whole-building test, manually identified on original RGB cubes (no candidate vertices used as observed).
# 1200x1200 face scaled from 2560, report crop_y offset baked into the picks below.
for name,i,f,x,y in [('电子与光学工程学院、柔性材料(未来技术)学院',4,'r',245,769),('电子与光学工程学院、柔性材料(未来技术)学院',5,'r',374,721),('体育馆(旧馆)',11,'b',664,657),('体育馆(旧馆)',0,'b',551.5,657.5)]:
 key='仙林/'+name;t=buildings[key];z={'feature':key,'outer_index':i,'face':f,'x_px':(x+.5)*2560/1200-.5,'y_px':(y+.5)*2560/1200-.5,'lonlat':t['geometry']['coordinates'][0][i],'target_height_m_above_grade':t['properties']['height_m']};points.append(z);extra.append(z)
fit_groups=['仙林/图书馆','仙林/地理与生物信息学院','仙林/集成电路科学与工程学院']; groups=np.array([t['feature'] for t in points]);fit=np.isin(groups,fit_groups);xyz=np.array([np.r_[xy,tr(*xy)+r['target_height_m_above_grade']]for r in points for xy in [np.array(WGS_TO_M(*r['lonlat']))-tr.origin]]); rays=np.array([cube_ray({'face':r['face'],'pixel':[r['x_px'],r['y_px']]},2560) for r in points])
prior=json.loads((folder/'aerial.json').read_bytes())['scenes'][sid];start=np.r_[prior['xy_m'],prior['z_m']];q,e=project_fit(xyz,rays,fit,start);B=basis(q.x); stat=lambda ar:dict(n=len(ar),median=float(np.median(ar)),rms=float(np.sqrt(np.mean(ar**2))),max=float(max(ar)))
# Repeat from offset starts; never use an upright orientation constraint or geo/caption prior residual.
mult=[]
for dx,dy,dz in [(0,0,0),(30,30,15),(-30,40,-15),(40,-40,-20)]:
 qq,_=project_fit(xyz,rays,fit,start+[dx,dy,dz]);mult.append(dict(seed_delta_xyz=[dx,dy,dz],max_abs_solution_delta_m_or_deg=float(max(abs(qq.x-q.x)))))
base14=np.arange(len(points))<14;loo={};elo=[]
for k in sorted(set(groups[base14])):
 qq,er=project_fit(xyz,rays,base14 & (groups!=k),start);w=er[groups==k];elo.extend(w.tolist());loo[k]=dict(held_errors_deg=w.tolist(),centre_xyz_m=qq.x[:3].tolist(),tilt_params_deg=qq.x[4:].tolist())
rank=int(np.linalg.matrix_rank(q.jac));er=stat(e[~fit]);heading=float(np.degrees(np.arctan2(B[0,2],B[1,2]))%360)
assert rank==6 and er['max']<4 and er['rms']<2,er
binding={'scene':sid,'xy_m':q.x[:2].tolist(),'z_m':float(q.x[2]),'heading_deg':heading,'cube_rdf_to_enu':B.tolist(),'fit_kind':'full_pose','status':'supported_pose','holdout_independence':'whole_objects','holdout_angle_deg':er}
opt=recipe(sid,binding,91,20,960,540,65); im=crop(a.faces,(960,540),91,20,65,np.asarray(opt['cube_to_grid_rdf']));im.save(a.crop)
out={'format':'postcard-aerial-object-resection/1','scope':'Dingshan photo-based six-DOF working pose, not a published absolute geodetic survey; no game or recognizability signoff. No orientation/height constrained to zero; no floor-person height test applies to an aerial camera.','input_files':{f.relative_to(R).as_posix():sha(f) for f in [ff,R/'map/layers/buildings.geojson',R/'map/layers/terrain.geojson']},'source_commit':'85768499bc303656574d180da65413a133bb1f40','scene':sid,'new_manual_whole_building_checks':extra,'fit_groups':fit_groups,'checker_control_semantics':'Whole-object holdouts for validation; new object identities disclosed by map outline overlay, final pixel picks from separately enlarged source. Old roof->22.2 m from map is nominal, so map heights may share bias.','fit_angles_deg':stat(e[fit]),'holdout_angles_deg':er,'holdout_by_object_deg':{k:e[groups==k].tolist() for k in sorted(set(groups[~fit]))},'jacobian_rank':rank,'intrinsic_euler_xz_pitch_roll_parameters_deg':q.x[4:].tolist(),'multistart':mult,'loo_all_original_five_objects':loo,'loo_original_errors_deg':stat(np.array(elo)),'binding':binding,'camera_recipe':opt,'framed_photo':{'ath':91,'atv':20,'frustum':{'width':960,'height':540,'vfov':65},'source_default_fovtype':'MFOV at 120; postcard explicitly uses 65 vertical instead.','faces_sha256':{f:sha(a.faces/(f+'.jpg')) for f in 'frblud'},'leveled_reference_png_sha256':sha(a.crop)},'appearance_blind_review':'not_run'}
a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print(rank,er,out['holdout_by_object_deg'],opt)

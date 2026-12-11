"""Check whether far skyline stereo can supply the missing grade datum.
Pixels are reviewable control definitions, not released observation photography.
Run python admin_skyheight.py from this dir; default numerical replay needs no private photos.
With --trace the private SHA-verified cube faces are used to remeasure the facade plumbs.
"""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
h=Path(__file__).resolve().parent
r=(Path(sys.argv[sys.argv.index('--map-root')+1]) if '--map-root' in sys.argv else h.parent/'njupt-map').resolve()
sys.path.insert(0,str(r))
from src.bindings.panorama_visual import basis,plumb_basis,cube_ray,angle
from src.bindings.panorama_admin import edge
from src.bindings.panorama_air import CampusTerrain
p=h/'admin_stereo_height_inputs.json';I=json.loads(p.read_bytes());A=json.loads((r/'bindings/panoramas/aerial.json').read_bytes())['scenes']
N=lambda t: np.round(t,5).tolist(); T=CampusTerrain(r)
frozen=json.loads((r/'bindings/panoramas/studies/admin-horizontal-holdout.json').read_bytes())['primary'];eyeXY=np.asarray(frozen['xy_m']); yaw=frozen['front_grid_az_deg']
if '--trace' in sys.argv:
 for q in I['plumbs']:
  im=np.asarray(Image.open(h/'media/xl_gro_xzl'/f"{q['face']}800.png").convert('L'),float)
  line,count=edge(im,q['seed']);q.update(pixels=N(line),scanlines=count)
 sources=['xl_air_nanmen/b','xl_air_xybq/r','xl_air_jxlq/b','xl_air_jxlq/l']+['xl_gro_xzl/'+f for f in 'bflr']
 I['source_face_rgb_sha256']={f:json.loads((h/'media'/f'{f}.json').read_bytes())['rgb_sha256'] for f in sources}
 p.write_text(json.dumps(I,indent=2)+'\n')
tilt,hplumb=plumb_basis(I['plumbs'],800)
def camera(s):
 a=A[s];return np.r_[a['xy_m'],a['z_m']],basis([0,0,0,a['heading_deg'],0,0])
def vec(f,p):return cube_ray({'face':f,'pixel':p},800)
def ray(s,f,p):
 c,b=camera(s);return c,b@vec(f,p)
def triangulate(a,b):
 c,v=a;t,w=b
 ab=np.linalg.lstsq(np.column_stack((v,-w)),t-c,rcond=None)[0];a0=c+ab[0]*v;b0=t+ab[1]*w
 return (a0+b0)*.5,np.linalg.norm(a0-b0)
rg=basis([0,0,0,yaw,*tilt])
def ground_eye(P,v):return P[2]-np.linalg.norm(P[:2]-eyeXY)*v[2]/np.linalg.norm(v[:2])
def held(P,row):
 if row is None:return None
 c,v=ray('xl_air_jxlq',row[0],row[1:]); w=P-c
 wz=c[2]+np.linalg.norm(w[:2])*v[2]/np.linalg.norm(v[:2]);return dict(residual_deg=N(angle(v,w)),third_ray_height_difference_at_xy_m=N(wz-P[2]))
rows=[]
for ob in I['skylines']:
 a,b=ray('xl_air_nanmen','b',ob['a']),ray('xl_air_xybq','r',ob['b']);P,d=triangulate(a,b)
 e=ground_eye(P,rg@vec('b',ob['g']))
 # Pick uncertainty requested in equivalent 800px downsample units: move every
 # vertical coordinate independently; do not reassign landmark or refit pose.
 import itertools
 sensitivity=[]
 for aoff,boff,goff in itertools.product([-2,2],repeat=3):
  q,_=triangulate(ray('xl_air_nanmen','b',np.array(ob['a'])+[0,aoff]),ray('xl_air_xybq','r',np.array(ob['b'])+[0,boff]))
  sensitivity.append(ground_eye(q,rg@vec('b',np.array(ob['g'])+[0,goff])))
 rows.append(dict(id=ob['id'],xyz_m=N(P),ray_skew_m=N(d),eye_estimate_m=N(e),ground_eye_above_terrain_m=N(e-T(*eyeXY)),sensitivity_to_two_vertical_pixels_m=N([min(sensitivity),max(sensitivity)]),unfitted_third_aerial=held(P,ob['c'])))
out=dict(scene=I['scene'],format='pano-001-diagnostic/1',private_source=I['immutable_source'],inputs_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),source_aerial_sha256=hashlib.sha256((r/'bindings/panoramas/aerial.json').read_bytes()).hexdigest(),frozen_xy_m=N(eyeXY),frozen_grid_yaw_deg=yaw,terrain_at_frozen_camera_m=N(T(*eyeXY)),plumb_pitch_roll_deg=N(tilt),whole_gateway_post_held_plumb_error_deg=hplumb,objects=rows,vertical_spread_at_frozen_xy_m=N(np.ptp([o['eye_estimate_m'] for o in rows])),minimax_disagreement_m=N(np.ptp([o['eye_estimate_m'] for o in rows])/2),passes_height_gate=False,pose=None,meaning='Distant skylines independently support bearing but their roof triangulations fail as a common eye-level datum. A projected cap centre, large range, roof outlines and errors in the aerial pitch/z model limit stereo. Two-pixel sensitivity is a sensitivity experiment, not a full confidence interval. Neither a fit of all heights nor a rank of the three can replace a near, independently surveyed/pair-matched pavement tie.')
print(json.dumps(out,ensure_ascii=False,indent=2))

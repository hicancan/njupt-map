"""Numerically replay 2 disjoint six-axis camera resection sets, direct ground evidence and optical verticals.
From any working directory: python check_xybq_multi_range.py --root /path/to/njupt-map .
No image data are embedded or required for the replay; manual pixel traces are preserved."""
from pathlib import Path
import sys,argparse,json
import numpy as np
from scipy.spatial.transform import Rotation
h=argparse.ArgumentParser();h.add_argument('--root',type=Path);h.add_argument('--file',type=Path,default=Path(__file__).with_name('xybq-multi-range.json'));args=h.parse_args()
root=args.root or next(x for x in args.file.resolve().parents if (x/'src/bindings/panorama_visual.py').is_file());sys.path.insert(0,str(root))
from src.bindings.panorama_visual import project_fit,cube_ray,basis
d=json.loads(args.file.read_bytes());solution=d['mixed'];alt=d['ground'];p=solution['photos'];pr=solution['old_4D_prior_as_initial_point_only']['coords_and_heading'][:3]
def prep(p):
 return np.array([r['xyz'] for r in p]),np.array([cube_ray(dict(face=r['face'],pixel=r['uv']),2560) for r in p])
X,R=prep(p);G=np.array([r['object'] for r in p])
assert not (set(solution['training']['objects'])&set(solution['independent_disjoint_objects']['objects']))
for k in ['training','independent_disjoint_objects']:
 t=solution[k];sel=np.isin(G,t['objects']);res,e=project_fit(X,R,sel,pr)
 np.testing.assert_allclose(res.x,t['params'],atol=.00015);np.testing.assert_allclose((e[~sel]**2).mean()**.5,t['whole_holdout_angles_deg']['rms'],atol=.0001)
 assert np.linalg.matrix_rank(res.jac)==6
P=p+alt['new_observations'];X,R=prep(P);gr=np.array([x['above_authored_terrain_m']==0 for x in P]);s=alt['disjoint_altitude_modalities'];qs=[]
for mask,k in [(gr,'all_grade_param'),(~gr,'all_roof_param')]:
 q,e=project_fit(X,R,mask,pr);np.testing.assert_allclose(q.x,s[k],atol=.0002);qs.append(q.x)
dv=qs[0][:3]-qs[1][:3];assert np.linalg.norm(dv[:2])>5 and abs(dv[2])>6
q=np.asarray(solution['training']['params']);rs=R@basis(q).T
for idx,row in zip(np.where(gr)[0],alt['freeze_mixed_fit_checks']):
 target=X[idx];ray=rs[idx];at=q[:2]+ray[:2]*(target[2]-q[2])/ray[2];xy=float(np.linalg.norm(at-target[:2]));np.testing.assert_allclose(xy,row['miss_at_authored_grade_m'],atol=1e-5)
for row in d['gravity']['measured_verticals']:
 n=np.cross(*[cube_ray(dict(face=row['face'],pixel=p),2560) for p in row['pixels']]);n/=np.linalg.norm(n);np.testing.assert_allclose(abs(np.degrees(np.arcsin(n@basis(q)[2]))),row['absolute_mixed_pose_miss_deg'],atol=1e-6)
assert d['survey_error_bound_m'] is None and d['certified_ground_scale'] is False
print('OK: two disjoint 6DOF solutions; nine footprint/grade tests; roof-only vs grade-only checks; no certified ground-scale transfer')

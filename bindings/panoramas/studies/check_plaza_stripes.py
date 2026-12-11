"""Recompute the plaza range/grade check from observed numeric ties; no imagery is needed.

python check_plaza_stripes.py --map-root /path/to/njupt-map --observations plaza-stripes.json --check
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys
import numpy as np
from scipy.optimize import least_squares

def calculate(root, observation):
    root = Path(root).resolve()
    sys.path.insert(0, str(root))
    from src.bindings.panorama_air import CampusTerrain
    from src.bindings.panorama_visual import cube_ray
    p = root / 'bindings' / 'panoramas'
    for fn, digest in observation['bound_map_inputs_sha256'].items():
        if hashlib.sha256((root/fn).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Bound input changed: {fn}')
    affine = runpy.run_path(str(p/'register_gate_road.py'))['registration'](
        root, json.loads((p/'gate-road-controls.json').read_bytes()))
    A = np.array(affine['affine_uv1_to_xz'])
    old = json.loads((p/'studies/gate-plaza-result.json').read_bytes())
    B, cam = np.array(old['cube_rdf_to_enu']), np.array(old['candidate_xy_m'])
    terrain = CampusTerrain(root)
    d, observed, dem = [], [], []
    for row in observation['stripes_nearest_first']:
        pp, qq = [np.array([*uv, 1.]) @ A for uv in row['nadir_uv_1000']]
        ray = B @ cube_ray({'face':'f', 'pixel':row['front_uv_896']}, 896)
        h = ray[:2]/np.linalg.norm(ray[:2])
        station, _ = np.linalg.solve(np.column_stack([h, pp-qq]),pp-cam)
        if station <= 0: raise ValueError('Stripe projects behind the camera')
        d.append(station)
        observed.append(ray[2]/np.linalg.norm(ray[:2]))
        dem.append(terrain(*(cam+station*h)))
    d, observed, dem = map(np.asarray, (d, observed, dem))
    def fit(mask):
        return least_squares(lambda x: observed[mask]-(x[0]-x[1]/(d[mask]+x[2])),
                             [.02,1.3,0.], bounds=([-.5,.1,-2.],[.5,4.,2.])).x
    keep = np.arange(len(d)); full = fit(keep)
    deg = lambda a: float(np.degrees(np.arctan(a)))
    return dict(station_m=d.tolist(), eye_if_DEM_m=(dem-d*observed).tolist(),
                grade_angle_deg=deg(full[0]), eye_above_slope_m=float(full[1]),
                range_offset_m=float(full[2]),
                jackknife_angles_deg=[deg(fit(np.delete(keep,i))[0]) for i in keep],
                source_DEM_grade_angle_deg=deg(np.polyfit(d,dem,1)[0]))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--map-root',type=Path,required=True)
    ap.add_argument('--observations',type=Path,required=True)
    ap.add_argument('--check',action='store_true',help='fail on disagreement with recorded results')
    args=ap.parse_args(); observation=json.loads(args.observations.read_bytes())
    got=calculate(args.map_root,observation)
    if args.check:
        expected=dict(observation['floating_origin_fit'])
        expected.pop('rise_per_m')
        expected.update(station_m=[x['station_m'] for x in observation['stripes_nearest_first']],
                        eye_if_DEM_m=[x['eye_if_DEM_m'] for x in observation['stripes_nearest_first']],
                        source_DEM_grade_angle_deg=observation['source_DEM_grade_angle_deg'])
        for key, value in expected.items():
            np.testing.assert_allclose(got[key],value,atol=.003,rtol=0.,err_msg=key)
    print(json.dumps(got,indent=2,allow_nan=False))
if __name__ == '__main__': main()

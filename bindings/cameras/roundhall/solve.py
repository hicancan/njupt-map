"""Refit the local three-frame registration from measured control pairs.

The only inputs are controls.json and numerical libraries. No image, target
silhouette, triangle, benchmark result, or future revision enters the solver.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def arrays(data, frames, ids):
    anchors = data['controls']
    world = np.array([anchors[key]['world_m'] for key in ids], dtype=np.float64)
    pixels = np.array([[f['pixels'][key] for key in ids] for f in frames], dtype=np.float64)
    scales = np.array([anchors[key]['scale_px'] for key in ids], dtype=np.float64)
    return world, pixels, scales


def camera_matrix(size, f):
    w, h = size
    return np.array([[f, 0, (w-1)/2], [0, f, (h-1)/2], [0, 0, 1.]])


def project(xyz, motion, origin, f, size):
    xyz_camera = (xyz-origin) @ Rotation.from_rotvec(motion[:3]).as_matrix().T + motion[3:]
    depth = xyz_camera[:, 2]
    # All controls are many metres in front of the camera. Keep the residual
    # finite during optimization; any solution with non-positive depth is rejected.
    xy = f*xyz_camera[:, :2] / np.maximum(depth[:, None], .1) + (np.array(size)-1)/2
    return xy, depth


def fit(world, pixels, scales, size):
    origin = world.mean(0)
    # Lens metadata are absent. All three frames share one focal length, square
    # pixels, a centered principal point and zero lens distortion.
    f_min, f_max = size[1] * np.array([.50, 3.75])
    local = np.ascontiguousarray(world-origin)
    if np.linalg.matrix_rank(local) != 3:
        raise ValueError('control set is not spatially three-dimensional')

    def errors(p):
        motions, f = p[1:].reshape(-1, 6), np.exp(p[0])
        result = [((project(world, m, origin, f, size)[0]-xy) / scales[:, None]).ravel()
                  for m, xy in zip(motions, pixels, strict=True)]
        return np.concatenate(result)

    best = None
    for guess in np.geomspace(f_min*1.12, f_max*.87, 7):
        K = camera_matrix(size, guess)
        starts = []
        for xy in pixels:
            ok, rot, shift = cv2.solvePnP(local, np.ascontiguousarray(xy), K, None,
                                         flags=cv2.SOLVEPNP_SQPNP)
            if not ok:
                break
            starts.extend([*rot.ravel(), *shift.ravel()])
        if len(starts) != 6 * len(pixels):
            continue
        limits = ([np.log(f_min), *([-np.inf]*len(starts))],
                  [np.log(f_max), *([np.inf]*len(starts))])
        result = least_squares(errors, [np.log(guess), *starts], bounds=limits,
                               loss='soft_l1', f_scale=1., ftol=1e-10, xtol=1e-10, gtol=1e-10,
                               max_nfev=800)
        f = float(np.exp(result.x[0]))
        motions = result.x[1:].reshape(-1,6)
        if not result.success or not all(min(project(world,m,origin,f,size)[1]) > 1. for m in motions):
            continue
        if best is None or result.cost < best[0]:
            best = (result.cost, f, motions)
    if best is None:
        raise ValueError('no converged shared focal length with positive depths')
    return best[0], best[1], best[2], origin, (f_min,f_max)


def residuals(xy0, xy1, depth, ids):
    result = {}
    for identity, a, b, z in zip(ids, xy0, xy1, depth, strict=True):
        delta = a-b
        result[identity] = {
            'predicted_xy': a.round(3).tolist(),
            'delta_xy': delta.round(3).tolist(),
            'error_px': round(float(np.linalg.norm(delta)), 3),
            'depth_m': round(float(z), 3),
        }
    return result


def rms(result):
    return round(float(np.sqrt(np.mean([p['error_px']**2 for p in result.values()]))), 3)


def solve(data, cross_validate=True):
    frames = list(data['frames'].items())
    size = data['native_size']
    keys = list(data['controls'])
    ids = [k for k in keys if data['controls'][k]['use']=='fit']
    world, pixels, scales = arrays(data, [f for _,f in frames], ids)
    cost, f, motions, origin, limits = fit(world, pixels, scales, size)
    singular_values = np.linalg.svd(world-world.mean(0), compute_uv=False)
    dims = np.ptp(world,axis=0)
    checks = {}
    records = {}
    for i, ((name, frame), motion) in enumerate(zip(frames, motions, strict=True)):
        R = Rotation.from_rotvec(motion[:3]).as_matrix()
        q = Rotation.from_matrix(R.T @ np.diag([1,-1,-1])).as_quat()
        q = q if q[3] >= 0 else -q
        details = {}
        for role in ('fit','holdout','excluded_diagnostic'):
            items = [k for k in keys if data['controls'][k]['use']==role]
            w, px, _ = arrays(data, [frame], items)
            uv,z = project(w,motion,origin,f,size)
            details[role] = residuals(uv, px[0], z, items)
        depth = [p['depth_m'] for p in details['fit'].values()]
        records[name] = {
            'source': {**data['source'], 'seconds': frame['seconds']},
            'source_frame_sha256': frame['source_frame_sha256'],
            'position': (origin-R.T@motion[3:]).round(8).tolist(),
            'quaternion': q.round(12).tolist(),
            'fov_v_deg': round(float(2*np.degrees(np.arctan(size[1]/2/f))),9),
            'width': size[0], 'height': size[1],
            'method':'local-registered-controls-shared-focal-soft-l1',
            'residual_px':rms(details['fit']),
            'controls_manifest':'controls.json',
        }
        checks[name] = {
            **details,
            'fit_rms_px': rms(details['fit']),
            'holdout_rms_px': rms(details['holdout']),
            'image_span_px': np.ptp(pixels[i],axis=0).tolist(),
            'control_depth_span_m': [min(depth),max(depth)],
        }
    cv = {}
    if cross_validate:
        groups = {data['controls'][x]['group'] for x in ids}
        for group in sorted(groups):
            retained = [data['controls'][x]['group']!=group for x in ids]
            drop = ~np.asarray(retained)
            wc,pc,sc = world[retained],pixels[:,retained],scales[retained]
            wc_test,pc_test=world[drop],pixels[:,drop]
            withheld=np.asarray(ids)[drop].tolist()
            if len(wc)<6 or np.linalg.matrix_rank(wc-wc.mean(0))!=3:
                cv[group]={'fit': 'underdetermined'}
                continue
            try:
                _,fo,mo,oo,_=fit(wc,pc,sc,size)
            except ValueError as e:
                cv[group]={'fit':str(e)}
                continue
            e={}
            for i,(name, _) in enumerate(frames):
                uv,z=project(wc_test,mo[i],oo,fo,size)
                e[name]=residuals(uv,pc_test[i],z,withheld)
                checks[name].setdefault('leave_anchor_out',[]).extend(row['error_px'] for row in e[name].values())
            cv[group]={'focal_px':round(fo,6), 'observations':e}
        for row in checks.values():
            d=row.get('leave_anchor_out',[])
            row['leave_anchor_out_rms_px']=round(float(np.sqrt(np.mean(np.square(d)))),3) if d else None
    diagnostics = {
        'control_source_pack':data['reference_geometry'],
        'physical_anchor_groups':sorted({data['controls'][x]['group'] for x in ids}),
        'focal_px':round(f,6), 'focal_bounds_px':list(limits),
        'normalized_fit_cost':round(cost,8),
        'world_span_east_north_up_m':dims.round(3).tolist(),
        'world_centered_singular_values_m':singular_values.round(5).tolist(),
        'frames':checks, 'grouped_leave_anchor_out':cv,
    }
    return records, diagnostics


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--skip-cross-validation',action='store_true')
    args=p.parse_args()
    data=json.loads(args.data.read_bytes())
    cameras,report=solve(data,not args.skip_cross_validation)
    args.out.mkdir(exist_ok=True,parents=True)
    for name,obj in {**cameras, 'registration-metrics':report}.items():
        (args.out/f'{name}.json').write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()

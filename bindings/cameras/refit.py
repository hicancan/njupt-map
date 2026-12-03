"""Refit a registered camera to its saved source measurements, without reading a video.

python bindings/cameras/refit.py bindings/cameras/BV1bN41177FV-208.json
Add --leave-one-out for held-point errors conditional on the fitted shot lens.
Requires numpy, scipy and opencv-python-headless. Prints results; never overwrites bindings.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def measurements(c):
    return (np.array([a['world_m'] for a in c['controls']]),
            np.array([a['pixel_xy'] for a in c['controls']]))


def intrinsic(c, f):
    return np.array([[f, 0, (c['width']-1)/2], [0, f, (c['height']-1)/2], [0, 0, 1.]])


def shot_focal(c):
    X, xy = measurements(c)
    local = X - X.mean(axis=0)
    scale = c['height']/540
    best = None
    for f in np.array((400, 650, 950, 1350))*scale:
        K = intrinsic(c, f)
        ok, r, t = cv2.solvePnP(local, xy, K, None, flags=cv2.SOLVEPNP_SQPNP)
        if not ok:
            continue

        def errors(a):
            world = local @ Rotation.from_rotvec(a[:3]).as_matrix().T + a[3:6]
            return (world[:, :2]/world[:, 2:3].clip(1)*np.exp(a[6]) + K[:2, 2] - xy).ravel()

        opt = least_squares(errors, [*r.ravel(), *t.ravel(), np.log(f)],
                            bounds=([-np.inf]*6+[np.log(250*scale)], [np.inf]*6+[np.log(1650*scale)]),
                            ftol=1e-11, xtol=1e-11, gtol=1e-11, max_nfev=600)
        if best is None or opt.cost < best.cost:
            best = opt
    if best is None:
        raise ValueError('no positive-depth pose for focal keyframe')
    return np.exp(best.x[6])


def fixed_lens_pose(X, xy, K):
    centre = X.mean(0)
    local = np.ascontiguousarray(X-centre)
    ok, r, t = cv2.solvePnP(local, xy, K, None, flags=cv2.SOLVEPNP_SQPNP)
    if not ok:
        raise ValueError('fixed-focal camera solution failed')
    r, t = cv2.solvePnPRefineLM(local, xy, K, None, r, t)
    cv = cv2.Rodrigues(r)[0]
    if (local @ cv.T+t.ravel())[:, 2].min() <= 0:
        raise ValueError('fitted controls behind camera')
    return centre, r, t, cv


def refit(file, leave_one_out=False):
    c = json.loads(file.read_bytes())
    source = c['source']['id'].removeprefix('bilibili-')
    master = file.with_name(f"{source}-{c['focal_keyframe_seconds']}.json")
    f = shot_focal(json.loads(master.read_bytes()))
    K = intrinsic(c, f)
    X, xy = measurements(c)
    centre, r, t, cv = fixed_lens_pose(X, xy, K)
    local = X-centre
    q = Rotation.from_matrix(cv.T @ np.diag([1, -1, -1])).as_quat()
    predicted = cv2.projectPoints(local, r, t, K, None)[0][:, 0]
    result = dict(position=(centre-cv.T@t.ravel()).tolist(), quaternion=(q if q[3]>=0 else -q).tolist(),
                  fov_v_deg=np.degrees(2*np.arctan(c['height']/(2*f))),
                  residual_px=np.sqrt(np.mean(np.sum((predicted-xy)**2, axis=1))))
    if leave_one_out:
        errors = []
        for i in range(len(X)):
            other = np.arange(len(X)) != i
            centre, r, t, cv = fixed_lens_pose(X[other], xy[other], K)
            held = X[i:i+1]-centre
            if (held @ cv.T+t.ravel())[0, 2] <= 0:
                raise ValueError(f'held point {i} projects behind the camera')
            pixel = cv2.projectPoints(held, r, t, K, None)[0][0, 0]
            errors.append(float(np.linalg.norm(pixel-xy[i])))
        result['held_point_px_at_fixed_lens'] = errors
        result['held_point_rms_px_at_fixed_lens'] = float(np.sqrt(np.mean(np.square(errors))))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('camera', type=Path)
    parser.add_argument('--leave-one-out', action='store_true')
    args = parser.parse_args()
    print(json.dumps(refit(args.camera, args.leave_one_out), indent=2, allow_nan=False))

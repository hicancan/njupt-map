"""Refit frame 52 with all observations of each target group withheld, including focal length.

Run from the repository: python bindings/cameras/campus/check_groups.py
Needs the same numerical dependencies as bindings/cameras/refit.py; emits no camera changes.
"""
import importlib.util
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('campus_refit', HERE.parent/'refit.py')
refit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refit)
GROUPS = {'dining': {'二食堂'}, 'housing': {'竹苑13栋', '竹苑14栋', '竹苑15栋'}, 'library': {'图书馆'}}


def evaluate(camera, name):
    held_names = GROUPS[name]
    pts = [*camera['controls'], *camera['holdouts']]
    # The frozen 21 marks are partitioned only by physical asset, never by fit error.
    train, held = [], []
    for p in pts:
        (held if p['form'].split('/')[2] in held_names else train).append(p)
    if not train or not held:
        raise ValueError('empty control or held building group')
    trial = {**camera, 'controls': train}
    f = refit.shot_focal(trial)
    k = refit.intrinsic(camera, f)
    x, uv = refit.measurements(trial)
    centre, rv, tv, rotate = refit.fixed_lens_pose(x, uv, k)

    def errors(points):
        xyz = np.asarray([p['world_m'] for p in points])
        uv = np.asarray([p['pixel_xy'] for p in points])
        if np.min(((xyz-centre) @ rotate.T+tv.ravel())[:, 2]) <= 0:
            raise ValueError('non-positive depth')
        image = cv2.projectPoints(xyz-centre, rv, tv, k, None)[0][:, 0]
        return np.linalg.norm(image-uv, axis=1)

    a, b = errors(train), errors(held)
    low, high = np.asarray([250., 1650.])*camera['height']/540.
    return {'controls': len(train), 'withheld': len(held), 'focal_px': round(f, 3),
            'hit_focal_limit': bool(min(abs(f-low), abs(f-high)) < .01),
            'control_rms_px': round(float(np.sqrt(np.mean(a*a))), 3),
            'held_rms_px': round(float(np.sqrt(np.mean(b*b))), 3),
            'held_max_px': round(float(b.max()), 3)}


if __name__ == '__main__':
    c = json.loads((HERE/'BV1934y1g7zT-52.json').read_bytes())
    print(json.dumps({name: evaluate(c, name) for name in GROUPS}, indent=2))

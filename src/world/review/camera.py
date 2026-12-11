"""Leveled krpano cube to rectilinear view; angles are degrees clockwise/right and down."""
from __future__ import annotations
import hashlib
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates


def sha(path):
    with Path(path).open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()


def basis(ath, atv):
    """Columns right, down, forward in reference frame (x right, y down, z forward)."""
    a, v = np.radians([ath, atv])
    if not np.isfinite([a, v]).all():
        raise ValueError("nonfinite view angle")
    sa, ca, sv, cv = np.sin(a), np.cos(a), np.sin(v), np.cos(v)
    return np.array([[ca, -sa*sv, sa*cv], [0., cv, sv], [-sa, -ca*sv, ca*cv]])


# For a forward-facing observer, down-face image top borders front; up-face
# image bottom borders front. Side faces are upright, not mirrored.
FACE_BASIS = {k: basis(a, v) for k, a, v in (
    ('f', 0, 0), ('r', 90, 0), ('b', 180, 0), ('l', -90, 0),
    ('u', 0, -90), ('d', 0, 90))}


def rays(size, ath, atv, vfov):
    w, h = size
    if not 0 < vfov < 179 or min(w, h) < 1 or max(w, h) > 8192:
        raise ValueError('invalid camera frustum')
    px, py = np.meshgrid(np.arange(w)+.5-w/2, np.arange(h)+.5-h/2)
    f = h / (2 * math.tan(math.radians(vfov) / 2))
    return np.stack((px/f, py/f, np.ones_like(px)), axis=-1) @ basis(ath, atv).T


def face_ray(face, x, y, n):
    """For image coordinates with left/top image boundary = 0,0, centers at i+.5."""
    r = FACE_BASIS[face] @ np.array([2*x/n-1, 2*y/n-1, 1])
    return math.degrees(math.atan2(r[0], r[2])), math.degrees(math.atan2(r[1], math.hypot(r[0], r[2])))


def crop(directory, size, ath, atv, vfov, cube_to_grid_rdf=None, *, face_ext="jpg"):
    """Bilinearly sample pixel centers. Only selected faces are decoded, never resized."""
    if cube_to_grid_rdf is None:
        dr = rays(size, ath, atv, vfov)
    else:
        R = rotation(cube_to_grid_rdf)
        az, el = world_angles(R, ath, atv)
        # Engine cannot roll its world-up axis. Sample the *same* frustum
        # back into the photographed cube, including any measured cube roll.
        dr = rays(size, az, el, vfov) @ R
    axis = np.argmax(np.abs(dr), axis=2)
    result = np.empty((size[1], size[0], 3), dtype=np.uint8)
    for axis_id, positive, negative in ((0, 'r', 'l'), (1, 'd', 'u'), (2, 'f', 'b')):
        for face, sign in ((positive, True), (negative, False)):
            k = (axis == axis_id) & ((dr[..., axis_id] >= 0) == sign)
            if not np.any(k):
                continue
            with Image.open(Path(directory)/f'{face}.{face_ext}') as im:
                if im.width != im.height:
                    raise ValueError(f'non-square {face}')
                arr = np.asarray(im.convert('RGB'))
            cam = dr[k] @ FACE_BASIS[face]
            uv = ((cam[:, :2]/cam[:, 2:]+1)*arr.shape[0]/2-.5).T
            for c in range(3):
                result[..., c][k] = map_coordinates(arr[..., c], [uv[1], uv[0]], order=1, mode='nearest')
    return Image.fromarray(result)


def rotation(matrix):
    r = np.asarray(matrix, dtype=float)
    if (r.shape != (3,3) or not np.allclose(r.T@r,np.eye(3),rtol=0,atol=3e-5)
        or not np.isclose(np.linalg.det(r),1.,rtol=0,atol=3e-5)):
        raise ValueError('invalid cube rotation')
    return r


def world_angles(R, ath, atv):
    x, d, n = R @ basis(ath, atv)[:,2]
    return math.degrees(math.atan2(x,n)), math.degrees(math.atan2(d,math.hypot(x,n)))


def supported(binding):
    if binding.get('status')=='verified_pose': return True
    if binding.get('status')!='supported_pose' or binding.get('holdout_independence')!='whole_objects':
        return False
    h=binding.get('holdout_angle_deg',{})
    return (h.get('n',0)>=2 and 0<=h.get('rms',float('inf'))<=2.
            and h.get('max',float('inf'))<=5
            and binding.get('cube_rdf_to_enu') is not None and binding.get('z_m') is not None)


def recipe(scene, binding, ath, atv, width=960, height=540, vfov=65):
    """Return an engine camera only for an independently supported ground binding."""
    if not supported(binding):
        raise ValueError(f'{scene}: pose not verified')
    x, n = binding['xy_m']
    z, heading = binding['z_m'], binding['heading_deg']
    if not np.isfinite([x,n,z,heading,ath,atv,width,height,vfov]).all():
        raise ValueError('nonfinite pose')
    if min(width, height) <= 0 or not -89 <= atv <= 89 or not 1 <= vfov <= 120:
        raise ValueError('unsupported frustum')
    if 'cube_to_grid_rdf' in binding:
        R=rotation(binding['cube_to_grid_rdf'])
    elif binding.get('cube_rdf_to_enu') is not None:
        # Coordinate permutation ENU → (grid east, down, north).
        R=rotation(np.array([[1,0,0],[0,0,-1],[0,1,0]]) @ np.asarray(binding['cube_rdf_to_enu']))
    elif binding.get('cube_level_status')=='verified_level':
        R=basis(heading,0)
    else:
        raise ValueError('cube-to-grid tilt/level unverified')
    if abs(math.remainder(world_angles(R,0,0)[0]-heading,360))>.1:
        raise ValueError('matrix and published yaw disagree')
    a, v = world_angles(R,ath,atv)
    # ground/terrain y indexes are the center of the topmost solid voxel. The
    # continuous surface is its upper face (+0.5 m); our measured eye altitude
    # is relative to that surface, already including camera height, NOT foot y.
    return dict(scene=scene, eye_xyz=[x-.5, z+.5, n-.5], ath=ath, atv=atv,
                heading_grid_deg=heading, cube_to_grid_rdf=R.tolist(), yaw_luanti_rad=math.radians(-a),
                pitch_luanti_rad=math.radians(v), width=width, height=height,
                vfov_deg=vfov, fov_setting=vfov/min(1.4,max(1.,math.sqrt(1.6/(width/height)))))

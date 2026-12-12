"""Compare renders from one calibrated optical center without changing geometry.

The legacy client has centered intrinsics and no camera roll. Capture a
wider, level-roll frame at the same eye, then rectify using rays only. This
never aligns one rendering to the other by matching pixels or features.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image


def basis(yaw: float, pitch: float) -> np.ndarray:
    """Engine yaw/pitch, three.js coordinates [east, up, south]."""
    forward = np.array([-math.sin(yaw) * math.cos(pitch), -math.sin(pitch),
                        -math.cos(yaw) * math.cos(pitch)])
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    return np.column_stack((right, -up, forward))


def centered_lens(width: int, height: int, vfov: float) -> np.ndarray:
    f = height / (2 * math.tan(math.radians(vfov) / 2))
    return np.array([[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]])


def optical_pose(profile: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    eye = np.asarray(profile["eye_eus"], dtype=float)
    r = np.column_stack([profile[k + "_eus"] for k in ("right", "up", "forward")])
    r[:, 1] *= -1
    k = np.asarray(profile["K"], dtype=float)
    if (eye.shape != (3,) or r.shape != (3, 3) or k.shape != (3, 3)
            or not all(np.isfinite(x).all() for x in (eye, r, k))
            or not np.allclose(r.T @ r, np.eye(3), atol=2e-5)
            or not np.isclose(np.linalg.det(r), 1, atol=2e-5)
            or not np.allclose(k[2], [0, 0, 1], atol=1e-9)
            or k[0, 0] <= 0 or k[1, 1] <= 0):
        raise ValueError("invalid calibrated camera")
    return eye, r, k


def legacy_pose(profile: dict) -> dict:
    eye, r, _ = optical_pose(profile)
    f = r[:, 2]
    return {"xyz": [eye[0] - .5, eye[1] - 1.47, -eye[2] - .5],
            "yaw_rad": math.atan2(-f[0], -f[2]) % math.tau,
            "pitch_rad": -math.asin(float(f[1]))}


def rectify(image: Image.Image, output_profile: dict,
            src_yaw: float, src_pitch: float, src_vfov: float) -> Image.Image:
    _, target, k = optical_pose(output_profile)
    source = basis(src_yaw, src_pitch)
    h = centered_lens(*image.size, src_vfov) @ source.T @ target @ np.linalg.inv(k)
    w, height = output_profile["viewport"]
    h /= h[2, 2]
    if (w, height) == image.size and np.allclose(h, np.eye(3), rtol=0, atol=1e-10):
        return image.copy()
    corners = h @ np.asarray([[.5, w - .5, w - .5, .5], [.5, .5, height - .5, height - .5],
                              [1, 1, 1, 1]])
    if not np.all(corners[2] > 0):
        raise ValueError("source camera cannot cover a rear-facing ray")
    rays_x, rays_y = corners[:2] / corners[2]
    if (rays_x.min() < .5 or rays_y.min() < .5 or
            rays_x.max() > image.width - .5 or rays_y.max() > image.height - .5):
        raise ValueError("source capture does not cover the calibrated frame")
    return image.transform((w, height), Image.Transform.PERSPECTIVE,
                           tuple(h.ravel()[:8]), Image.Resampling.BICUBIC)

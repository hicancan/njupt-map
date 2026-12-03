"""Measure a labelled object silhouette at a registered camera, in source pixels.

python -m src.twin.compare CAMERA.json --render silhouette.png
python -m src.twin.compare CAMERA.json --pack-dir build/twin --save-mask mask.png

A non-binary colour preview is not a semantic mask. Supply an exact flat --rgb
object colour for an ID pass, or a binary/transparent silhouette. The packed
geometry path isolates the named building(s), including their detailed chunks;
the annotated evaluation window excludes foreground occlusion when necessary.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from .camera_profile import excluded_material_ids, load as load_camera, target


def _size(camera):
    return int(camera['width']), int(camera['height'])


def _raster(size, polygons):
    mask = Image.new('L', size, 0)
    pen = ImageDraw.Draw(mask)
    for poly in polygons:
        pen.polygon([tuple(p) for p in poly], fill=255)
    return np.asarray(mask) > 0


def reference_masks(camera, region=None, occlusion=None):
    size = _size(camera)
    ref = (target(camera) if region is None
           else camera.get('additional_regions', {})[region])
    selected = _raster(size, ref['positive_polygons'])
    for poly in ref.get('holes', []):
        selected &= ~_raster(size, [poly])
    valid = (_raster(size, ref['evaluation_polygons']) if ref.get('evaluation_polygons')
             else np.ones(selected.shape, dtype=bool))
    for poly in ref.get('ignore_polygons', []):
        valid &= ~_raster(size, [poly])
    if occlusion is not None:
        # White/true means unevaluable foreground; never recode it as background.
        # A genuine non-target object (terrace, water reflection) stays valid.
        if occlusion.shape != valid.shape:
            raise ValueError('occlusion mask must use native camera size')
        valid &= ~occlusion.astype(bool)
    return selected, valid


def quaternion_matrix(q):
    x, y, z, w = np.asarray(q, dtype=float) / np.linalg.norm(q)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def _project(camera, xyz):
    # Camera local +X right, +Y up, -Z forward; quaternion is camera-to-ENU.
    r = quaternion_matrix(camera['quaternion'])
    p = (np.asarray(xyz) - camera['position']) @ r
    p *= [1., -1., -1.]
    w, h = _size(camera)
    f = .5*h/np.tan(np.radians(camera['fov_v_deg'])/2)
    uv = p[..., :2] * f / np.maximum(p[..., 2:], 1e-8) + [(w-1)/2, (h-1)/2]
    return uv, p[..., 2]


def packed_silhouette(camera, directory):
    """Equivalent to preview mesh placement, isolated on black for an ID pass."""
    from .pack import COARSE, PALETTE, read_section
    directory = Path(directory)
    manifest = json.loads((directory/'manifest.json').read_bytes())
    blob = (directory/manifest['pack']).read_bytes()
    def section(r):
        i = r['offset']
        return read_section(blob[i:i+r['length']])
    eager = section(manifest['eager'])
    palette_size = sum(bool(row[6] & PALETTE) for row in eager[0])
    ids = {manifest['buildings'].index(b) for b in target(camera)['buildings']}
    excluded = excluded_material_ids(camera, manifest)
    detailed = {b for chunk in manifest['chunks'] for b in chunk['buildings']}
    chunks = [c for c in manifest['chunks'] if ids.intersection(c['buildings'])]
    img = Image.new('L', _size(camera), 0)
    pen = ImageDraw.Draw(img)
    for local, is_chunk in [(eager, False), *((section(c), True) for c in chunks)]:
        for row in local[3]:
            x, y, z, qx, qy, qz, qw, mesh, building, _, flags, _ = row
            if building not in ids or (not is_chunk and flags & COARSE and building in detailed):
                continue
            if is_chunk and mesh < palette_size:
                table, v, ix, _ = eager
            else:
                table, v, ix, _ = local
                mesh -= palette_size if is_chunk else 0
            off, nv, fi, ni, scale, material, _ = table[mesh]
            if material in excluded:
                continue
            rot = quaternion_matrix([qx, qy, qz, qw])
            vertices = (v['p'][off:off+nv] * scale) @ rot.T + [x, y, z]
            pixels, depth = _project(camera, vertices)
            faces = ix[fi:fi+ni].reshape(-1, 3)
            # A building that actually cuts the near plane needs proper clipping,
            # rather than silently scoring a partially discarded silhouette.
            if ((depth[faces].min(axis=1) <= 1e-5) & (depth[faces].max(axis=1) > 1e-5)).any():
                raise ValueError('object crosses near plane; render a clipped semantic pass')
            for face in faces[depth[faces].min(axis=1) > 1e-5]:
                pen.polygon([tuple(point) for point in pixels[face]], fill=255)
    return np.asarray(img) > 0


def read_mask(path, size, rgb=None):
    with Image.open(path) as im:
        if im.size != size:
            raise ValueError(f'expected {size}; got {im.size}. Do not resize a validation mask.')
        if rgb is not None:
            return np.all(np.asarray(im.convert('RGB')) == rgb, axis=2)
        if 'A' in im.getbands() and im.getchannel('A').getextrema()[0] == 0:
            return np.asarray(im.getchannel('A')) > 127
        g = np.asarray(im.convert('L'))
        if not np.isin(g, [0, 255]).all():
            raise ValueError('input is not a binary mask; supply an ID pass and --rgb R,G,B')
        return g > 0


def _interior(mask):
    result = mask.copy()
    result[0, :] = result[-1, :] = result[:, 0] = result[:, -1] = False
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        result &= np.roll(mask, (dy, dx), axis=(0, 1))
    return result


def _distances(a, b):
    try:
        from scipy.spatial import cKDTree
    except ImportError:  # NumPy-only reference; avoid N-edge × M-edge allocations.
        chunks = []
        for i in range(0, len(a), 64):
            a1 = a[i:i+64].astype(np.float64)
            nearest = np.full(len(a1), np.inf)
            for j in range(0, len(b), 512):
                delta = a1[:, None] - b[None, j:j+512]
                nearest = np.minimum(nearest, (delta * delta).sum(axis=2).min(axis=1))
            chunks.extend(np.sqrt(nearest))
        return np.asarray(chunks)
    return cKDTree(b).query(a)[0]


def measure(render, reference, valid):
    if not (render.shape == reference.shape == valid.shape) or not valid.any():
        raise ValueError('unaligned or empty evaluation region')
    union = int(((render | reference) & valid).sum())
    intersection = int(((render & reference) & valid).sum())
    if union == 0:
        raise ValueError('empty union; no object to measure')
    # Image borders and clipping-window borders are not object boundaries.
    keep = _interior(valid)
    a = np.argwhere(render & ~_interior(render) & keep)
    b = np.argwhere(reference & ~_interior(reference) & keep)
    errors = np.concatenate((_distances(a, b), _distances(b, a))) if len(a) and len(b) else None
    return dict(iou=intersection/union, intersection_px=intersection, union_px=union,
                evaluated_px=int(valid.sum()), render_edge_px=len(a), reference_edge_px=len(b),
                boundary_mean_px=float(errors.mean()) if errors is not None else None,
                boundary_p95_px=float(np.percentile(errors, 95)) if errors is not None else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('camera', type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--render', type=Path); group.add_argument('--pack-dir', type=Path)
    p.add_argument('--region', help='named extra region; omit for the primary per-frame benchmark')
    p.add_argument('--score-set', type=Path, help='use a frozen external annotation set for either camera revision')
    p.add_argument('--occlusion-mask', type=Path, help='native binary image: white = ignore in both masks')
    p.add_argument('--rgb', help='object RGB in semantic render (e.g. 255,0,0)')
    p.add_argument('--save-mask', type=Path)
    args = p.parse_args()
    cam = load_camera(args.camera, args.score_set)
    if args.region and args.region not in cam.get('additional_regions', {}):
        p.error('no such extra region for this frame')
    rgb = list(map(int, args.rgb.split(','))) if args.rgb else None
    if rgb and (len(rgb) != 3 or not all(0 <= x < 256 for x in rgb)):
        p.error('--rgb needs three 8-bit integers')
    mask = (read_mask(args.render, _size(cam), rgb) if args.render
            else packed_silhouette(cam, args.pack_dir))
    ignore = read_mask(args.occlusion_mask, _size(cam)) if args.occlusion_mask else None
    if args.save_mask:
        Image.fromarray(mask.astype(np.uint8)*255).save(args.save_mask)
    print(json.dumps(measure(mask, *reference_masks(cam, args.region, ignore)), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()

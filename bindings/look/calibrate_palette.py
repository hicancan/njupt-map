"""Review paired uncalibrated video/display RGB. No dependency of the scene compiler."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def image(path):
    with Image.open(path) as im:
        return np.asarray(im.convert('RGB'), dtype=np.float64) / 255.


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def linear(rgb):
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055)**2.4)


def srgb(rgb):
    return np.where(rgb <= .0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 0.)**(1/2.4) - .055)


def lab(rgb):
    xyz = linear(rgb) @ np.array([[.4124564, .2126729, .0193339], [.3575761, .7151522, .1191920],
                                  [.1804375, .0721750, .9503041]])
    xyz /= [.95047, 1., 1.08883]
    f = np.where(xyz > (6/29)**3, np.cbrt(xyz), xyz/(3*(6/29)**2)+4/29)
    return np.array([116*f[1]-16, 500*(f[0]-f[1]), 200*(f[1]-f[2])])


def luminance(rgb):
    return rgb @ [.2126, .7152, .0722]


def acceptance(p):
    # Trimming and an edge guard reduce shadows, specular highlights and
    # footprint/camera mismatch. They cannot label physically pure albedo.
    lum = luminance(p)
    stable = (p.max(axis=2) < 247./255.) & (p.min(axis=2) > 6./255.)
    if not stable.any():
        return stable
    lo, hi = np.quantile(lum[stable], [.17, .88])
    dx = np.abs(lum-np.roll(lum, 1, axis=1))
    dy = np.abs(lum-np.roll(lum, 1, axis=0))
    return stable & (lum >= lo) & (lum <= hi) & (dx < .047) & (dy < .047)


def row_stat(reference, before, after):
    mask = acceptance(reference) & acceptance(before)
    # One fixed mask selected without examining the candidate.
    mask[:2,:] = False; mask[-2:,:] = False
    mask[:,:2] = False; mask[:,-2:] = False
    count = int(mask.sum())
    if count < max(120, mask.size*.05):
        return {'eligible': False, 'selected_pixels': count, 'total_pixels': mask.size,
                'reason': 'too few intersecting unsaturated, mid-luma, low-gradient pixels'}
    rgb_ref = np.median(reference[mask], axis=0)
    rgb_pre = np.median(before[mask], axis=0)
    row = {'eligible': True, 'selected_pixels': count, 'total_pixels': mask.size,
           'reference_rgb': (rgb_ref*255.).round(3).tolist(),
           'before_rgb': (rgb_pre*255.).round(3).tolist(),
           'reference_luma_iqr': (255.*np.subtract(*np.quantile(luminance(reference[mask]),[.75,.25]))).item(),
           'before_luma_iqr': (255.*np.subtract(*np.quantile(luminance(before[mask]),[.75,.25]))).item(),
           'linear_ratio': (linear(rgb_ref)/np.maximum(linear(rgb_pre), .015)).round(5).tolist(),
           'before_delta_e76': float(np.linalg.norm(lab(rgb_ref)-lab(rgb_pre)))}
    if after is not None:
        rgb_post = np.median(after[mask], axis=0)
        row.update(after_rgb=(rgb_post*255.).round(3).tolist(),
                   after_delta_e76=float(np.linalg.norm(lab(rgb_ref)-lab(rgb_post))))
    return row


def swatch(h):
    return np.array([int(h[i:i+2], 16) for i in (1,3,5)])/255.


def short_hex(rgb):
    return '#' + ''.join(f'{n:02X}' for n in np.round(255*np.clip(rgb, 0., 1.)).astype(int))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('regions','frames','before','materials','report'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--after',type=Path)
    a = ap.parse_args()
    spec = json.loads(a.regions.read_text(encoding='utf8'))
    material = json.loads(a.materials.read_text(encoding='utf8'))
    measures, files, fits = [], {}, defaultdict(list)
    cache = {}
    for roi in spec['regions']:
        name = roi['view']; profile = spec['profiles'][name]
        if name not in cache:
            receipt_path = a.before/(name+'.json')
            if not receipt_path.exists() and a.after is None and roi['role']=='holdout':
                measures.append({**roi,'eligible':False,'reason':'awaiting held-out baseline render','selected_pixels':0})
                continue
            receipt = json.loads(receipt_path.read_text(encoding='utf8'))
            if (profile['seconds'],profile['video_sha256']) != (receipt['source_seconds'], receipt['source_sha256']):
                raise ValueError('media identity differs for '+name)
            ref = a.frames/receipt['reference_local_filename']
            base = a.before/(name+'.png')
            after = a.after/(name+'.png') if a.after else None
            if sha(ref) != receipt['reference_sha256'] or sha(base) != receipt['render_sha256']:
                raise ValueError('baseline capture hash differs for '+name)
            files[name] = {**profile,'camera_sha256':receipt['camera_sha256'],
                           'decoded_reference_sha256':sha(ref),'before_sha256':sha(base),
                           'comparison_time':receipt['clock'],'after_sha256':sha(after) if after else None}
            cache[name] = (image(ref),image(base),image(after) if after else None)
        sample = cache[name]
        x,y,X,Y = roi['xyxy']
        if not all(i.shape[::-1][1:] == tuple(spec['size']) for i in sample if i is not None):
            raise ValueError('image shape differs for '+name)
        stat = row_stat(*(i[y:Y,x:X] if i is not None else None for i in sample))
        measures.append({**roi,**stat})
        if stat['eligible'] and roi['role']=='fit':
            fits[roi['target']].append(np.log(stat['linear_ratio']))
    proposals = {}
    for key,logs in fits.items():
        ratio = np.exp(np.median(logs,axis=0))
        factors = np.exp(np.clip(np.median(logs,axis=0)*.27,-.37,.37))
        if key in material:
            old = swatch(material[key]['base_color'])
            evaluated = np.clip(srgb(linear(old)*factors),old-22./255.,old+22./255.)
            proposals[key] = {'old':material[key]['base_color'],'bounded_reference':short_hex(evaluated),
                              'linear_target_ratio':ratio.round(4).tolist(),'linear_factors':factors.round(4).tolist()}
        else:
            proposals[key] = {'linear_target_ratio':ratio.round(4).tolist(),'linear_factors':factors.round(4).tolist()}
    report = {'space':'display RGB assumed sRGB after ffmpeg decode; originals tagged limited BT.709 YCbCr/transfer/primaries, no calibrated chart/white balance/exposure',
              'method':'paired centre-of-material regions; trim encoded luma quantiles 0.17–0.88, clip channels outside 6–247, low gradients, 2 px rim; mask selected from reference and baseline only; display Delta E76 is not physical albedo',
              'regions_sha256':sha(a.regions),'files':files,'measures':measures,'proposals':proposals}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for m in measures:
        print(m['role'],m['target'],m['view'],m['selected_pixels'],
              m.get('reference_rgb'),m.get('before_rgb'),m.get('after_rgb'),
              m.get('before_delta_e76'),m.get('after_delta_e76'))
    print(json.dumps(proposals,indent=2,ensure_ascii=True))


if __name__ == '__main__':
    main()

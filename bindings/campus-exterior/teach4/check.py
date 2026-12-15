"""Inspect teaching building 4 from the authored map and its actual compiled pack.

Run from this checkout: PYTHONPATH=. uv run python bindings/campus-exterior/teach4/check.py \
    --pack build/twin [--emit /tmp/teach4-review]
No photograph, video, internet, fitted camera, or reference raster is required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
from PIL import Image
from shapely.geometry import box, shape
from shapely.ops import unary_union

from src.map.authored import ROOT, project_local, load_layers, origin_of
from twinview_compile.compare import _project, measure, packed_silhouette, reference_masks
from twinview_compile.pack import COARSE, load_pack, read_packed_section

BID = '仙林/教4'
CLIP = 'BV1bN41177FV'
HERE = Path(__file__).resolve().parent
ASSOCIATIONS = [('188', '6/楼梯1'), ('188', '6/楼梯2'), ('187', '5/楼梯8')]


def read(p):
    return json.loads(p.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inspect_roofs(cfg, forms, cores):
    masses = [forms[f'form/{BID}/{i}'][1] for i in (186, 187, 188)]
    cx, cy = unary_union(masses).centroid.coords[0]
    houses = [it for it in cfg['roof']['equipment'] if it['c'] == 'roof-headhouse']
    metrics = []
    for it, (form, suffix) in zip(houses, ASSOCIATIONS, strict=True):
        roof = forms[f'form/{BID}/{form}'][1]
        stair = cores[f'{BID}/{suffix}']
        dx, dy = it['offset_m']
        w, d = it['w_m'], it['d_m']
        assert not it.get('yaw_deg'), 'implement rotated footprint for changed grammar'
        body = box(cx+dx-w/2, cy+dy-d/2, cx+dx+w/2, cy+dy+d/2)
        if not roof.covers(body) or (form != '188' and not masses[-1].disjoint(body)):
            raise ValueError(f'No full exposed roof support for {suffix}')
        metrics.append(dict(core=suffix, form=form, offset_m=[dx,dy], size_m=[w,d,it['h_m']],
                            centre_gap_m=round(body.centroid.distance(stair.centroid),3),
                            core_fraction=round(body.intersection(stair).area/stair.area,5),
                            roof_edge_clearance_m=round(body.distance(roof.boundary),3)))
    return metrics


def project_errors(camera, xyz, pixels, is_building):
    uv, depth = _project(camera, xyz)
    if np.any(depth <= 0):
        raise ValueError('Control point behind camera')
    vector = uv-pixels
    rms = lambda v: round(float(np.sqrt(np.mean(np.sum(v*v, axis=1)))),3)
    return dict(target_four_rms_px=rms(vector[is_building]),
                other_five_rms_px=rms(vector[~is_building]),
                all_nine_rms_px=rms(vector))


def review(packdir, emit=None):
    manifest, blob = load_pack(packdir)
    target_id = manifest['buildings'].index(BID)
    eager = read_packed_section(blob, manifest['eager'])
    seats = {}
    for row in eager[3]:
        if row[10] & COARSE:
            seats.setdefault(manifest['buildings'][row[8]],set()).add(float(row[2]))
    seat = lambda id_: next(iter(seats[id_])) if len(seats[id_]) == 1 else None
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    if np.max(np.abs(origin - np.array(manifest['origin_easting_northing']))) > .002:
        raise ValueError('Pack and authorship horizontal origins differ')
    forms = {f['properties']['id']:(f['properties'],project_local(shape(f['geometry']),origin))
             for f in read(ROOT/'map/layers/building_forms.geojson')['features']}
    cores = {f['properties']['id']:project_local(shape(f['geometry']),origin) for f in layers['cores']}
    cfg = read(ROOT/'twin/buildings/教4.json')
    lock = read(ROOT/'bindings/terrain/frame-datum-lock.json')['cameras'][f'{CLIP}-31']
    shift = lock['camera_z_shift_m']
    chunks = [c for c in manifest['chunks'] if target_id in c['buildings']]
    rough = sum(r[8] == target_id and bool(r[10] & COARSE) for r in eager[3])
    fine = sum(sum(r[8] == target_id for r in read_packed_section(blob,c)[3]) for c in chunks)
    out = dict(wire_sha256=sha(blob), total_pack_bytes=len(blob),
               manifest_bytes=(packdir/'manifest.json').stat().st_size,
               vertical_origin_egm2008_m=manifest['vertical_datum']['origin_m'],
               locked_camera_dz_m=shift, target_seat_m=seat(BID),
               geom=inspect_roofs(cfg,forms,cores),
               delivery=dict(coarse_instances=rough, detail_instances=fine, touched_tiles=len(chunks),
                             touched_tile_bytes=sum(c['length']for c in chunks),
                             touched_tile_raw_bytes=sum(c['raw_length']for c in chunks),
                             shared_palette_bytes=manifest['palette']['length']),
               frames=[])
    if emit:
        emit.mkdir(parents=True,exist_ok=True)
    for sec in (31,32,33,34):
        path=ROOT/'bindings/cameras'/f'{CLIP}-{sec}.json'
        if sec == 31 and sha(path.read_bytes()) != lock['camera_sha256']:
            raise ValueError('Frozen terrain witness has changed')
        old=read(path); cam=deepcopy(old);cam['position'][2] += shift
        ctl=old['controls']; xyz0=np.array([p['world_m'] for p in ctl])
        course=np.array([p['form'].rsplit('/',1)[0].removeprefix('form/') for p in ctl])
        xyz=[]
        for p, bid in zip(ctl, course, strict=True):
            props, poly = forms[p['form']]
            x,y=poly.exterior.coords[p['vertex_index']]
            z = 0. if p['height']=='ground' else props['top']
            xyz.append([x,y,z+seat(bid)])
        xyz=np.array(xyz); selected=course==BID; pixels=np.array([p['pixel_xy'] for p in ctl])
        if (int(selected.sum()),len(selected)) != (4,9):
            raise ValueError('Reference groups changed')
        xy_dmax=np.linalg.norm(xyz[:,:2]-xyz0[:,:2],axis=1).max()
        reference,window=reference_masks(cam)
        frame=dict(second=sec, cam_sha256=sha(path.read_bytes()), annotation=old['annotation'],
                   horizontal_control_delta_max_m=round(float(xy_dmax),8),
                   legacy_flat_controls_px=project_errors(old,xyz0,pixels,selected))
        for name, camera in [('legacy_pose_terrain',old),('locked_pose_terrain',cam)]:
            mask=packed_silhouette(camera,packdir)
            result=measure(mask,reference,window)
            frame[name]=dict(iou=round(result['iou'],6),edge_mean_px=round(result['boundary_mean_px'],3),
                             edge_p95_px=round(result['boundary_p95_px'],3),evaluated_px=result['evaluated_px'],
                             **project_errors(camera,xyz,pixels,selected))
            if emit and name == 'locked_pose_terrain':
                Image.fromarray((mask*255).astype(np.uint8)).save(emit/f'{sec}-model-ID.png')
                # Model and frozen geometric annotations only; no video pixels.
                ref=reference&window; pred=mask&window
                palette=np.array([[28,32,40],[240,115,70],[64,175,214],[200,210,215]],dtype=np.uint8)
                Image.fromarray(palette[ref.astype(np.uint8)*2+pred]).save(emit/f'{sec}-overlap.png')
                (emit/f'{sec}-camera.json').write_text(json.dumps(camera,ensure_ascii=False)+'\n')
        out['frames'].append(frame)
    return out


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pack',type=Path,required=True)
    p.add_argument('--emit',type=Path)
    args=p.parse_args()
    print(json.dumps(review(args.pack,args.emit),ensure_ascii=False,indent=2))

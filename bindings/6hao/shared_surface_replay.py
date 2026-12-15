"""Recreate only the two common venue patches and five corridor-side stances.

The owner retains the three checksum-bound, image-free measuring receipts.
This script reads the author layers but never modifies published geometry.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import transform

from src.map.authored import WGS_TO_M, load_layers
from src.map.indoor_nav import CORRIDOR_CLEARANCE_M, XY_ROUNDING_M

m = import_module("bindings.6hao.exterior_registration")
HERE = Path(__file__).resolve().parent
VENUES = {1: [("仙林/中兴报告厅", 1)], 2: [("仙林/学科楼中会议室", 2), ("仙林/学科楼大会议室", 2)]}
SURFACES = 'e306772c598e90d6924d829c1be639149f80a59ed87ef7f787b01851409947db'
STANCES = '7af303d1713f5780f4b4e55bc1668b96e516e67509c73b08f9df9f43317c8e77'


def receipt(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'wrong or stale measurement receipt: {path.name}')
    return json.loads(data)


def run(shell_receipt, surface_receipt, stance_receipt, root=HERE.parents[1]):
    audit = m.read(HERE/'storey-shell-audit.json')
    upper = {v['source']: v for v in receipt(shell_receipt, audit['upper_receipt']['sha256'])['sources']}
    surfaces = receipt(surface_receipt, SURFACES)['views']
    stances = receipt(stance_receipt, STANCES)
    study = m.read(HERE/'exterior-registration.json')
    building = study['building']
    layers = load_layers(root)
    shell = transform(WGS_TO_M, shape(next(f['geometry'] for f in layers['buildings']
                                              if f['properties']['id'] == building)))
    origin = np.asarray(shell.bounds[:2])
    control = (np.asarray(shell.simplify(.6).exterior.coords[:-1])-origin)[[0, 1, 4, 5]]
    plates = {f['properties']['parent']: transform(WGS_TO_M, shape(f['geometry']))
              for f in layers['floor_plates']}
    places = {f['properties']['id']: f['properties'] for f in layers['places']}
    out = {}
    for floor, venues in VENUES.items():
        polygon_views, stance_views = [], []
        for photo, observations in stances[f'floor{floor}'].items():
            view = surfaces[photo]
            if floor == 1:
                extent, width = study['views'][photo], study['frame_px']
            else:
                spec = upper[photo]
                extent, width = spec['end_faces_plus_two_street_checks_px'], spec['frame_px']
            mapper = m.pixel_similarity(np.asarray(extent)[:4], control)[3]
            x, y, w, h = view['crop']

            def project(marks):
                pixel = ([x, y]+np.asarray(marks)*[w, h]/np.asarray(view['display']))*width/[4096, 3072]
                return mapper(pixel)+origin

            polygon_views.append(project(view['edges']))
            stance_views.append(project(observations))
        if len(polygon_views) != 2 or len(stance_views) != 2:
            raise ValueError('two independent source editions required')
        trace = Polygon(np.mean(polygon_views, axis=0))
        replay = trace.intersection(shell)
        plate = plates[f'{building}/{floor}']
        refs = [r for venue, n in venues for r in places[venue]['corridor_arrivals']]
        expected_len = sum(n for _, n in venues)
        if len(refs) != expected_len or any(len(x) != expected_len for x in stance_views):
            raise ValueError('expected one source-backed pair per ordinary venue opening')
        body = [Point(WGS_TO_M(*r['stand'])) for r in refs]
        calc = np.mean(stance_views, axis=0)
        residual = max(Point(p).distance(saved) for p, saved in zip(calc, body, strict=True))
        # The old public patch is now part of a larger, independently witnessed
        # stair lobby/corridor. Check containment without requiring equal extents.
        polygon_residual = max(Point(q).distance(plate) for q in replay.exterior.coords)
        contained = plate.buffer(XY_ROUNDING_M).covers(replay)
        continuous = LineString(body).buffer(CORRIDOR_CLEARANCE_M) if len(body) > 1 else body[0].buffer(CORRIDOR_CLEARANCE_M)
        out[floor] = {
            'unserialized_shell_clipping_sqm': round(trace.area-replay.area, 3),
            'authored_surface_sqm': round(plate.area, 3),
            'original_patch_contained_at_wire_precision': bool(contained),
            'maximum_original_vertex_distance_from_current_plate_m': round(polygon_residual, 5),
            'stand_max_after_wgs84_quantization_m': round(residual, 5),
            'stand_clearance_m': [round(p.distance(plate.boundary), 3) for p in body],
            'continuous_body_path_inside_shared_surface': bool(plate.covers(continuous)),
        }
        if not (residual <= XY_ROUNDING_M and contained and polygon_residual <= XY_ROUNDING_M and plate.covers(continuous)):
            raise ValueError(f'authored shared geometry disagrees with confirmed ordinary stances on floor {floor}')
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('upper_shells', 'surfaces', 'stances'):
        ap.add_argument(name, type=Path)
    args = ap.parse_args()
    print(json.dumps(run(args.upper_shells, args.surfaces, args.stances), ensure_ascii=False, indent=2))

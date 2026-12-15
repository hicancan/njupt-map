"""Check a single ordinary passenger lift and its actual threshold in each of five source storeys."""
from __future__ import annotations

import argparse
from functools import reduce
from importlib import import_module
import json
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import transform
from wayfind_graph.indoor import IndoorPolicy, boundary_sites

from src.map.authored import WGS_TO_M, load_layers
from src.map.indoor_nav import CORRIDOR_CLEARANCE_M, XY_ROUNDING_M

stairs = import_module('bindings.6hao.shared_stair_replay')
m = import_module('bindings.6hao.exterior_registration')
HERE = Path(__file__).resolve().parent
DIGEST = '7892f8f076372d64d29f0a0815274452b5bae4bc10fbc4748abd66d06f9e9319'


def audit(upper_receipt, lift_receipt, root=HERE.parents[1]):
    st = m.read(HERE/'exterior-registration.json')
    sh = m.read(HERE/'storey-shell-audit.json')
    upper = {r['source']: r for r in stairs.bound(upper_receipt, sh['upper_receipt']['sha256'])['sources']}
    r = stairs.bound(lift_receipt, DIGEST)
    files = {f['file']: f['floor'] for f in m.read(HERE/'source-inventory.json')['source']}
    if files != {k:v[0] for k,v in r['views'].items()}:
        raise ValueError('wrong floor or missing source')
    k = st['building']
    layers = load_layers(root)
    metric = lambda g: transform(WGS_TO_M, g)
    shell = metric(shape(next(f['geometry'] for f in layers['buildings'] if f['properties']['id']==k)))
    o = np.asarray(shell.bounds[:2])
    control = (np.asarray(shell.simplify(.6).exterior.coords[:-1])-o)[st['controls']['end_faces']]
    observed = {}
    for name, (n, outline, jamb, common) in r['views'].items():
        if n == 1:
            px, dims = st['views'][name], st['frame_px']
        else:
            px, dims = upper[name]['end_faces_plus_two_street_checks_px'], upper[name]['frame_px']
        convert = m.pixel_similarity(np.asarray(px)[:4], control)[3]
        x, y, w, h = r['crop']
        def project(marks):
            frame_px = ([x,y]+np.asarray(marks)*[w,h]/r['display'])*dims/st['original_size_px']
            return convert(frame_px)+o
        observed.setdefault(n,[]).append([project(a) for a in (outline,jamb,common)])
    def select(layer, kind=None):
        return {int(f['properties']['parent'].rsplit('/',1)[1]):metric(shape(f['geometry']))
                for f in layers[layer] if f['properties']['parent'].startswith(k+'/')
                and (kind is None or f['properties']['kind']==kind)}
    cs, ss, ps = select('cores','lift'), select('cores','stairs'), select('floor_plates')
    if cs.keys() != set(range(1,6)) or cs.keys()!=ss.keys() or cs.keys()!=ps.keys():
        raise ValueError('verify the actual pictured floor coverage')
    result = {}
    for n, views in sorted(observed.items()):
        raw, marks, feet = [np.mean([v[i] for v in views],axis=0) for i in range(3)]
        cab, stair, plate = cs[n], ss[n], ps[n]
        delta = cab.hausdorff_distance(Polygon(raw))
        if delta > XY_ROUNDING_M or not plate.covers(cab) or cab.intersects(stair):
            raise ValueError(f'{n}: lift shaft corrupt or intersects stair')
        face = LineString([raw[0],raw[3]])
        points = [Point(v) for v in marks]
        jamb = [face.interpolate(face.project(q)) for q in points]
        fit = max(a.distance(b) for a,b in zip(points,jamb,strict=True))
        opening = LineString(jamb)
        if not (.80 <= opening.length <= 1.3) or fit > .09:
            raise ValueError(f'{n}: no supported threshold at the pictured landing edge')
        waiting = Polygon([jamb[0].coords[0],jamb[1].coords[0],feet[1],feet[0]])
        if not plate.buffer(XY_ROUNDING_M).covers(waiting):
            raise ValueError(f'{n}: missing public waiting area')
        walk = plate.difference(cab.union(stair))
        sites = boundary_sites(cab,walk,IndoorPolicy())
        if len(sites)!=1 or sites[0].distance(opening)>XY_ROUNDING_M:
            raise ValueError(f'{n}: lift opens somewhere other than its measured common-side threshold')
        body = walk.buffer(-CORRIDOR_CLEARANCE_M)
        comps = list(body.geoms) if body.geom_type == 'MultiPolygon' else [body]
        if not any(v.distance(sites[0])<=CORRIDOR_CLEARANCE_M+.018 and
                   v.distance(stair)<=CORRIDOR_CLEARANCE_M+.018 for v in comps):
            raise ValueError(f'{n}: separated from the common landing at body radius')
        centres = [Polygon(v[0]).centroid for v in views]
        result[str(n)]={
            'source_views':len(views),
            'max_cross_view_cabin_center_m':round(max(a.distance(b) for a in centres for b in centres),3)
                if len(views)>1 else None,
            'cabin_area_m2':round(cab.area,3), 'schematic_opening_width_m':round(opening.length,3),
            'jamb_to_cabin_edge_adjustment_m':round(fit,3),
            'actual_solver_contact_to_opening_m':round(sites[0].distance(opening),4),
            'max_wire_cabin_shape_error_m':round(delta,4),
            'same_body_component_as_stair':True
        }
    common=reduce(lambda a,b:a.intersection(b),cs.values())
    if common.area < 1.4:
        raise ValueError('five traced passenger-car footprints no longer overlap')
    return {'storeys':result,'five_way_lift_overlap_m2':round(common.area,3),
            'modeled_passenger_lifts':1,'external_route_or_current_service_verified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('upper_shells',type=Path)
    p.add_argument('lift_marks',type=Path)
    args=p.parse_args()
    print(json.dumps(audit(args.upper_shells,args.lift_marks),ensure_ascii=False,indent=2))

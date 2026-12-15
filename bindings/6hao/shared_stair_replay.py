"""Audit the one ordinary stair bank and its adjoining lobbies on five floors.

One photo is not a second measurement. The owner retains only the pictured
points in the private mark receipt; no image or markings are required by the
campus build. Raw WGS84 snapping is not used to invent a connector.
"""
from __future__ import annotations

import argparse
from functools import reduce
import hashlib
from importlib import import_module
import json
from pathlib import Path

import numpy as np
from shapely.geometry import Point, Polygon, shape
from shapely.ops import transform
from wayfind_graph.indoor import IndoorPolicy, boundary_sites

from src.map.authored import WGS_TO_M, load_layers
from src.map.indoor_nav import CORRIDOR_CLEARANCE_M, XY_ROUNDING_M

m = import_module("bindings.6hao.exterior_registration")
HERE = Path(__file__).resolve().parent
SHA = '846922d9cd7103f278660bb9fcd2f8be9e3f29be5941d09f6ec10b1db7981a1d'


def bound(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f'source receipt hash differs: {path.name}')
    return json.loads(raw)


def audit(upper_receipt, stair_receipt, root=HERE.parents[1]):
    sh = m.read(HERE/'storey-shell-audit.json')
    upper = {r['source']: r for r in bound(upper_receipt, sh['upper_receipt']['sha256'])['sources']}
    src = bound(stair_receipt, SHA)
    st = m.read(HERE/'exterior-registration.json')
    image_storeys = {v['file']: v['floor'] for v in m.read(HERE/'source-inventory.json')['source']}
    if {k: v[0] for k, v in src['views'].items()} != image_storeys:
        raise ValueError('missing or mismatched source')
    layers = load_layers(root)
    k = st['building']
    metric = lambda geom: transform(WGS_TO_M, geom)
    shell = metric(shape(next(f['geometry'] for f in layers['buildings'] if f['properties']['id'] == k)))
    origin = np.array(shell.bounds[:2])
    controls = (np.asarray(shell.simplify(.6).exterior.coords[:-1])-origin)[st['controls']['end_faces']]
    projected = {}
    for file, (level, stairs, lobby) in src['views'].items():
        if level == 1:
            pixels, dims = st['views'][file], st['frame_px']
        else:
            row = upper[file]
            pixels, dims = row['end_faces_plus_two_street_checks_px'], row['frame_px']
        mapper = m.pixel_similarity(np.asarray(pixels)[:4], controls)[3]

        def project(points, clip):
            x, y, w, h = clip['crop']
            px = ([x, y]+np.asarray(points)*[w, h]/np.asarray(clip['display']))*dims/st['original_size_px']
            return mapper(px)+origin

        group = projected.setdefault(level, {'stair': [], 'lobby': [], 'hall': []})
        group['stair'].append(project(stairs, src))
        group['lobby'].append(project(lobby, src))
        if file in src['connections']['views']:
            group['hall'].append(project(src['connections']['views'][file], src['connections']))
    def floors(layer, kind=None):
        return {f['properties']['parent']: metric(shape(f['geometry'])) for f in layers[layer]
                if f['properties']['parent'].startswith(k+'/')
                and (kind is None or f['properties'].get('kind') == kind)}
    cores, plates = floors('cores', 'stairs'), floors('floor_plates')
    lifts = floors('cores', 'lift')
    common = reduce(lambda a, b: a.intersection(b), cores.values())
    if common.area < 7.5:
        raise ValueError('stair banks no longer vertically aligned')
    out = {}
    for level, records in sorted(projected.items()):
        refs = {key: Polygon(np.mean(views, axis=0)) for key, views in records.items() if views}
        raw, observed = refs['stair'], refs['lobby']
        floor = f'{k}/{level}'
        core, plate = cores[floor], plates[floor]
        delta = raw.hausdorff_distance(core)
        if not (shell.covers(core) and plate.covers(core) and delta <= XY_ROUNDING_M):
            raise ValueError(f'{level}: shaft outside its shared level or wrong registered shape')
        walkable = plate.difference(core)
        if floor in lifts:
            walkable = walkable.difference(lifts[floor])
        # A millimetre sliver from separately rounding the same edge can put
        # the first solver contact on the blind back of the stair. Require the
        # actual boundary candidate(s) to be on the photographed open side.
        opening = core.boundary.intersection(observed)
        sites = boundary_sites(core, walkable, IndoorPolicy())
        dis = max((site.distance(opening) for site in sites), default=float('inf'))
        if (not plate.buffer(XY_ROUNDING_M).covers(observed) or
            opening.length < CORRIDOR_CLEARANCE_M*2 or dis > XY_ROUNDING_M):
            raise ValueError(f'{level}: no open connection on the source-observed shared side')
        centres = [Polygon(v).centroid for v in records['stair']]
        between = max((a.distance(b) for a in centres for b in centres), default=0)
        result = {
            'source_views': len(centres),
            'independent_view_max_center_separation_m': round(between, 3) if len(centres) > 1 else None,
            'core_area_m2': round(core.area, 3), 'authored_partial_plate_m2': round(plate.area, 3),
            'max_wire_geometry_error_m': round(delta, 4),
            'shared_open_side_width_m': round(opening.length, 3),
            'candidate_spread_outside_observed_contact_m': round(dis, 4),
        }
        if 'hall' in refs:
            hall = refs['hall']
            if not plate.buffer(XY_ROUNDING_M).covers(hall):
                raise ValueError('inter-venue passage not retained')
            eroded = walkable.buffer(-CORRIDOR_CLEARANCE_M)
            comps = list(eroded.geoms) if eroded.geom_type == 'MultiPolygon' else [eroded]
            feet = [Point(WGS_TO_M(*a['stand'])) for f in layers['places']
                    if f['properties'].get('parent') == floor for a in f['properties'].get('corridor_arrivals', [])]
            if len(feet) != 4 or not any(all(part.covers(foot) for foot in feet)
                                        and min(part.distance(site) for site in sites) < CORRIDOR_CLEARANCE_M+.02
                                        for part in comps):
                raise ValueError('meeting stances and stair foot do not share a full-body corridor')
            result['meeting_stances_in_same_body_clear_component'] = len(feet)
        out[str(level)] = result
    return {'storeys': out, 'five_way_stair_overlap_m2': round(common.area, 3),
            'external_route_accepted_here': False, 'additional_lifts_assumed': 0}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('upper_shells', type=Path)
    p.add_argument('stair_marks', type=Path)
    a = p.parse_args()
    print(json.dumps(audit(a.upper_shells, a.stair_marks), ensure_ascii=False, indent=2))

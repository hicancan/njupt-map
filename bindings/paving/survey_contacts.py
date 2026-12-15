"""Freeze author-derived contact stations, then examine the actual encoded surface.

At each contact a 160 mm transverse section is clipped to transmitted triangles.
The upper height envelope and any missing XY intervals are measured analytically;
a grid of isolated height samples could miss a millimetric crack. This diagnostic
does not grant clearance, invent dry ground or replace the native full-path walk.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from shapely import STRtree, prepare, union_all
from shapely.geometry import LineString, Point, Polygon, box, shape

from twinview_compile.pack import COARSE, NONE, load_pack, read_packed_section

# Diagnostic reporting resolutions, not coefficients in the walking engine.
GAP_REPORT_M = 1.e-5
STEP_REPORT_M = 1.e-4
PHYSICAL_SUPPORT_ONLY = 0x0004
PHYSICAL_CONTRACT = "heightfield-walk/1"


def lines(geom):
    if geom.is_empty:
        return
    if geom.geom_type in ('LineString', 'LinearRing') and geom.length > 1.e-6:
        yield geom
    else:
        for part in getattr(geom, 'geoms', ()):
            yield from lines(part)


def domains(root):
    from src.map.authored import project_local, load_layers, origin_of
    from twinview_compile.paving import build_paving
    from twinview_compile.road_profiles import plan_roads

    layers = load_layers(root)
    origin = origin_of(layers)
    local = lambda g: project_local(g, origin)
    area = local(shape(layers['campuses'][0]['geometry'])).buffer(250)
    landscape = root / 'twin/landscape'
    rules = json.loads((landscape / 'ground.json').read_bytes())
    entries = json.loads((landscape / 'forecourts.json').read_bytes())
    road = plan_roads(layers, local, rules, area)
    plaza = build_paving(layers, local, rules, area, entries, carriageway=road.carriageway)
    road.exclude_walk(plaza.footprint)
    policy = rules['paving_partition']
    material = lambda name: union_all([poly for key, poly, z in plaza.faces if key == name])
    field, inlay = map(material, (policy['field_material'], policy['inlay_material']))
    claimed = plaza.footprint.union(road.footprint)
    prepare(claimed)
    groups = {
        'drive-plaza': plaza.footprint.boundary.intersection(road.carriageway.boundary),
        'walk-plaza': plaza.footprint.boundary.intersection(road.walkway.boundary),
        'field-inlay': field.boundary.intersection(inlay.boundary),
    }
    return plaza.footprint.envelope.buffer(1), claimed, road.footprint.boundary, groups


def stations(root, spacing=2., half=.08):
    """The same lock is used for every pack. Pins are recorded in the report."""
    if spacing <= 0 or half <= 0:
        raise ValueError('probe distances must be positive')
    extent, claimed, road_rim, groups = domains(root)
    out = {}
    for label, shared_edges in groups.items():
        samples = []
        for line in lines(shared_edges):
            n = math.ceil(line.length / spacing)
            for i in range(n):
                s = (i + .5) * line.length / n
                lo, hi = max(0., s - .02), min(line.length, s + .02)
                dx, dy = np.asarray(line.interpolate(hi).coords[0]) - line.interpolate(lo).coords[0]
                length = np.linalg.norm([dx, dy])
                if length < 1.e-8:
                    continue
                u = np.array([-dy, dx]) / length
                o = np.asarray(line.interpolate(s).coords[0])
                owned = claimed.covers(LineString([o - half*u, o + half*u]))
                near = road_rim.distance(Point(o)) <= half
                samples.append([*o.tolist(), *u.tolist(), bool(owned), bool(near)])
        out[label] = {'length_m': shared_edges.length, 'samples': sorted(samples)}
    digest = lambda f: hashlib.sha256((root / 'twin/landscape' / f).read_bytes()).hexdigest()
    return {'version': 1, 'crs': 'EPSG:32650, metres relative to manifest origin',
            'extent': list(extent.bounds), 'spacing_m': spacing, 'half_strip_m': half,
            'inputs': {'ground_policy_sha256': digest('ground.json'),
                       'forecourt_sha256': digest('forecourts.json')}, 'groups': out}


class Faces:
    """Quantized XY intersections and heights of dry eager ground, in one frame."""

    def __init__(self, pack, extent, surface='visual'):
        m, data = load_pack(pack)
        if surface not in ('visual', 'physical'):
            raise ValueError('unknown surface probe mode')
        contract = (m.get('ground_support') or {}).get('format')
        if surface == 'physical' and contract != PHYSICAL_CONTRACT:
            raise ValueError('explicit physical contract is missing; cannot substitute display geometry')
        self.sha = hashlib.sha256(data).hexdigest()
        if m.get('crs') != 'EPSG:32650' or m.get('origin_easting_northing') != [681692.108, 3554893.117]:
            raise ValueError('different metric coordinate frame from the frozen campus witnesses')
        table, vertices, indices, instances = read_packed_section(data, m['eager'])
        self.tris, self.refs, poly = [], [], []
        present = 0
        x0, y0, x1, y1 = extent.bounds
        for i, (x, y, z, qx, qy, qz, qw, mesh, building, room, flags, _) in enumerate(instances):
            physical = bool(flags & PHYSICAL_SUPPORT_ONLY)
            if physical != (surface == 'physical'):
                continue
            if physical and (flags & COARSE or building != NONE or room != NONE):
                raise ValueError('physical support must be a non-building, non-room eager instance')
            if flags & COARSE or building != NONE or room != NONE:
                continue
            present += int(physical)
            section_mesh = mesh - m['palette']['count']
            if section_mesh < 0:
                raise ValueError('non-building eager palette instance: extend the audit')
            start, size, first, count, step, material, _ = table[section_mesh]
            if physical:
                role = 'physical-support'  # the walk query never classifies a display material
            else:
                mat = m['materials'][material]
                if mat.get('pattern', {}).get('kind') == 'water':
                    continue
                role = mat['id']
            if (qx, qy, qz, qw) != (0, 0, 0, 32767):
                raise ValueError('rotated eager support: extend the audited transform')
            # The renderer multiplies and adds in f32, then walking tests in f64.
            xyz = (vertices['p'][start:start+size].astype(np.float32)*np.float32(step)
                   + np.array([x, y, z], dtype=np.float32)).astype(float)
            faces = xyz[indices[first:first+count].reshape(-1, 3)]
            near = ((faces[:, :, 0].max(1) >= x0) & (faces[:, :, 0].min(1) <= x1)
                    & (faces[:, :, 1].max(1) >= y0) & (faces[:, :, 1].min(1) <= y1))
            for t in np.flatnonzero(near):
                tri = faces[t]
                a, b, c = tri
                ab, ac = b-a, c-a
                det = ab[0]*ac[1] - ab[1]*ac[0]
                if abs(det) < 1.e-8:
                    continue
                self.tris.append((a, ab, ac, det))
                self.refs.append({'material': role, 'eager_instance': i, 'mesh_ref': mesh,
                                  'section_mesh_index': section_mesh, 'triangle': int(t),
                                  'tile_256m': [math.floor(x/256), math.floor(y/256)]})
                poly.append(Polygon(tri[:, :2]))
        if surface == 'physical' and not present:
            raise ValueError('physical contract declared but zero support-only instances')
        self.index = STRtree(poly)

    def spans(self, start, direction, length):
        """Clip line-axis coordinates against the three barycentric half-planes."""
        line = LineString([start, start + length*direction])
        for face in self.index.query(line):
            a, ab, ac, det = self.tris[face]
            dx, dy = start - a[:2]
            nx, ny = direction
            u, v = (dx*ac[1] - dy*ac[0])/det, (ab[0]*dy - ab[1]*dx)/det
            du, dv = (nx*ac[1] - ny*ac[0])/det, (ab[0]*ny - ab[1]*nx)/det
            lo, hi = 0., length
            for weight, drift in ((u, du), (v, dv), (1-u-v, -du-dv)):
                if abs(drift) < 1.e-12:
                    if weight < -1.e-10:
                        hi = -1.
                        break
                elif drift > 0:
                    lo = max(lo, -weight/drift)
                else:
                    hi = min(hi, -weight/drift)
            if hi-lo > 1.e-9:
                yield lo, hi, a[2]+u*ab[2]+v*ac[2], du*ab[2]+dv*ac[2], int(face)

    def strip(self, origin, direction, half):
        start, length = origin-half*direction, 2*half
        spans = list(self.spans(start, direction, length))
        events = sorted({0., length, *[edge for span in spans for edge in span[:2]]})
        prev, largest, holes = None, None, []
        gap = step = sharp = 0.
        height = lambda v, t: v[2] + t*v[3]
        def border(t, left):
            ends = [s for s in spans if abs(s[1 if left else 0]-t) < 1.e-7]
            if not ends:
                return None  # Gap reaches the edge of this diagnostic section.
            s = max(ends, key=lambda q: height(q, t))
            return {**self.refs[s[4]], 'edge_z_m': height(s, t)}
        for lo, hi in zip(events, events[1:]):
            if hi-lo < 1.e-9:
                continue
            active = [s for s in spans if s[0] <= (lo+hi)*.5 <= s[1]]
            if not active:
                gap, prev = max(gap, hi-lo), None
                if hi-lo > GAP_REPORT_M:
                    holes.append({'interval_m': [lo-half, hi-half], 'width_mm': (hi-lo)*1000,
                                  'centre_xy_m': (start+.5*(lo+hi)*direction).tolist(),
                                  'edges_xy_m': [(start+t*direction).tolist() for t in (lo, hi)],
                                  'negative_normal_side': border(lo, True),
                                  'positive_normal_side': border(hi, False)})
                continue
            first = max(active, key=lambda q: height(q, lo))
            last = max(active, key=lambda q: height(q, hi))
            z0, z1 = height(first, lo), height(last, hi)
            if prev is not None and abs(z0-prev[0]) > step:
                step = abs(z0-prev[0])
                largest = {'at_xy_m': (start+lo*direction).tolist(), 'heights': [prev[0], z0],
                           'materials': [self.refs[prev[1]]['material'], self.refs[first[4]]['material']]}
            prev, sharp = (z1, last[4]), max(sharp, abs(first[3]), abs(last[3]))
        return gap, step, sharp, largest, holes


def check(pack, lock, lock_sha, surface='visual'):
    mesh = Faces(pack, box(*lock['extent']), surface)
    out, half = {}, lock['half_strip_m']
    stats = lambda a: {'p50': float(np.percentile(a, 50)), 'p95': float(np.percentile(a, 95)), 'max': max(a)}
    for name, group in lock['groups'].items():
        rows, partial, partial_gap = [], 0, 0
        for x, y, nx, ny, owned, near in group['samples']:
            gap, step, slope, info, holes = mesh.strip(np.array([x, y]), np.array([nx, ny]), half)
            if not owned:
                partial += 1
                partial_gap += int(gap > GAP_REPORT_M)
                continue
            rows.append((gap, step, slope, [x, y], info, near, holes))
        if not rows:
            continue
        gaps, steps, slopes = ([r[i] for r in rows] for i in range(3))
        out[name] = {
            'mapped_contact_length_m': group['length_m'], 'fully_mapped_dry_sections': len(rows),
            'excluded_partial_source_sections': partial, 'voids_in_excluded_partial_sections': partial_gap,
            'missing_strip_over_10um': sum(1 for gap in gaps if gap > GAP_REPORT_M),
            'void_width_m': stats(gaps), 'dry_voids_over_10um': [h for r in rows for h in r[6]],
            'jumps_over_0_1mm_off_road_rim': sum(1 for r in rows if r[1] > STEP_REPORT_M and not r[5]),
            'upper_surface_jump_over_0_1mm': sum(1 for step in steps if step > STEP_REPORT_M),
            'step_witnesses': [{'station': r[3], 'jump_m': r[1], **r[4]} for r in rows if r[1] > STEP_REPORT_M],
            'jump_m': stats(steps), 'projected_slope': stats(slopes),
            'five_largest_jumps': [{'at': r[3], 'jump_m': r[1], 'detail': r[4], 'near_road_rim': r[5]}
                                   for r in sorted(rows, key=lambda r: r[1], reverse=True)[:5]],
        }
    return {'surface': surface, 'frozen_station_file_sha256': lock_sha, 'pack_sha256': mesh.sha,
            'spacing_m': lock['spacing_m'], 'half_strip_m': half, 'contacts': out}


def circle(pack, xy, radius, surface='visual'):
    # A measured approach sample, e.g. a few centimetres outside a stair flank.
    # It records even a tiny uncovered region, not just a point hitting a triangle.
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError('positive finite sample radius required')
    point = Point(xy); domain = point.buffer(radius, quad_segs=128)
    mesh = Faces(pack, domain.envelope.buffer(.001), surface)
    near = mesh.index.query(domain, predicate='intersects')
    covered = union_all([mesh.index.geometries[i].intersection(domain) for i in near])
    missing = domain.difference(covered)
    hit = mesh.index.query(point, predicate='covered_by')
    return {'surface': surface, 'pack_sha256': mesh.sha, 'anchor': list(xy), 'radius_m': radius, 'quadrant_segments': 128,
            'represented_centre': bool(len(hit)), 'centre_refs': [mesh.refs[i] for i in hit],
            'gap_area_m2': missing.area, 'disc_area_m2': domain.area,
            'missing_pct': 100*missing.area/domain.area}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    init = sub.add_parser('freeze')
    init.add_argument('map', type=Path); init.add_argument('lock', type=Path)
    init.add_argument('--every-m', type=float, default=2.); init.add_argument('--half-m', type=float, default=.08)
    run = sub.add_parser('check')
    run.add_argument('pack', type=Path); run.add_argument('lock', type=Path)
    disk = sub.add_parser('circle')
    disk.add_argument('pack', type=Path)
    for coordinate in ('x','y','radius'):
        disk.add_argument(coordinate, type=float)
    for probe in (disk, run):
        probe.add_argument('--surface', choices=['visual','physical'], default='visual')
    args = p.parse_args()
    if args.cmd == 'freeze':
        data = json.dumps(stations(args.map, args.every_m, args.half_m), ensure_ascii=False,
                          separators=(',', ':'), allow_nan=False).encode()
        encoded = gzip.compress(data, mtime=0)
        args.lock.write_bytes(encoded)
        print(hashlib.sha256(encoded).hexdigest())
    elif args.cmd == 'circle':
        print(json.dumps(circle(args.pack, (args.x,args.y), args.radius, args.surface), indent=2, allow_nan=False))
    else:
        encoded = args.lock.read_bytes()
        result = check(args.pack, json.loads(gzip.decompress(encoded)), hashlib.sha256(encoded).hexdigest(), args.surface)
        print(json.dumps(result, indent=2, allow_nan=False))

"""Cross-check native traces against localized quantized meshes and declared aperture polygons.

No path rerouting, clip overrides, or change to human size. Renderer slices are
independent geometry witnesses; they are not a replacement for WalkController
or a claim that every drawable crosses the walk body. Use a defensible space
selector and a source-authored opening footprint for pass/fail, not just a
distinctive material or a route line. A positive gap is outside the obstacle.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
from struct import Struct

import numpy as np
from pyproj import Transformer
from shapely import union_all
from shapely.geometry import LineString, Point, shape
from shapely.ops import polygonize
from twinview_compile.pack import load_pack, read_packed_section, resolve


BODY_RADIUS_M = 0.24
EYE_M = 1.6
Z_LEVELS_M = (0.25, 0.8, 1.25, EYE_M)
TRACE_HEADER = Struct('<dddQI')
MOVEMENT_LIMIT_M = 0.02501  # default 1.5 m/s at 60 Hz plus FP arithmetic


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_trace(path):
    data = path.read_bytes()
    pos = 0
    while pos < len(data):
        x, y, z, cursor, n = TRACE_HEADER.unpack_from(data, pos)
        pos += TRACE_HEADER.size
        end = pos + n
        if n > 1024 or end > len(data) or not np.isfinite((x, y, z)).all():
            raise ValueError(f'bad native trace framing at {pos}')
        support, phase = json.loads(data[pos:end])
        yield (x, y, z), cursor, support, phase
        pos = end


def local_route(path, m):
    data = json.loads(path.read_bytes())
    way = data.get('segment_way_ids')
    if 'points' in data:
        points = data['points']
    else:
        points = [p if isinstance(p, list) else p['position'] for p in data['routes'][0]['path']]
    if way is not None and len(way) != len(points) - 1:
        raise ValueError('way labels must refer to each actual segment')
    t = Transformer.from_crs('EPSG:4326', 'EPSG:32650', always_xy=True)
    x, y = t.transform(*np.array(points).T)
    x0, y0 = m['origin_easting_northing']
    xy = np.column_stack((x-x0, y-y0))
    if len(xy) < 2 or not np.isfinite(xy).all():
        raise ValueError('invalid route points')
    return LineString(xy), way


def rotated(p, pose):
    x, y, z, qx, qy, qz, qw, *_ = pose
    q = np.array([qx, qy, qz, qw], dtype=float)
    q /= np.linalg.norm(q)
    # Standard normalized quaternion, independent of core's vector transform.
    v = q[:3]
    t = 2 * np.cross(v, p)
    return p + q[3]*t + np.cross(v, t) + np.array([x, y, z])


def model_faces(m, blob, building, focus):
    bid = m['buildings'].index(building)
    p = read_packed_section(blob, m['palette'])
    pc = m['palette']['count']
    spread = np.array(focus.bounds)
    ranges = [('eager', m['eager'])]
    ranges += [('detail', d) for d in m['chunks'] if bid in d.get('buildings', ())]
    outputs = {'eager': [], 'detail': []}
    mats = {'eager': Counter(), 'detail': Counter()}
    for lod, desc in ranges:
        sec = read_packed_section(blob, desc)
        for row in sec[3]:
            ref, owner, _, flags, _ = row[7:]
            if owner != bid or flags & 0x4:
                continue
            mesh_source, i = resolve(p, pc, sec, ref)
            meshes, vertices, indices, _ = mesh_source
            offset, n, index0, count, scale, mat, _ = meshes[i]
            xyz = rotated(vertices['p'][offset:offset+n].astype(float)*scale, row)
            keep = (np.all(xyz[:, :2].max(axis=0) >= spread[:2]) and
                    np.all(xyz[:, :2].min(axis=0) <= spread[2:]))
            if not keep:
                continue
            faces = xyz[indices[index0:index0+count].reshape(-1, 3)]
            mask = np.all(faces[:, :, :2].max(axis=1) >= spread[:2], axis=1)
            mask &= np.all(faces[:, :, :2].min(axis=1) <= spread[2:], axis=1)
            if mask.any():
                name = m['materials'][mat]['id']
                mats[lod][name] += int(mask.sum())
                outputs[lod].append(faces[mask])
    return {lod: np.concatenate(rows) if rows else np.empty((0, 3, 3))
            for lod, rows in outputs.items()}, mats


def slices(faces, z):
    """Line segments of triangles meeting the indicated horizontal plane."""
    keep = (faces[:, :, 2].min(axis=1) <= z) & (faces[:, :, 2].max(axis=1) >= z)
    segments = []
    for face in faces[keep]:
        pts = set()
        for a, b in zip(face, np.roll(face, -1, axis=0)):
            d1, d2 = a[2]-z, b[2]-z
            if d1 == d2 == 0.:
                pts.update((tuple(np.round(a[:2], 8)), tuple(np.round(b[:2], 8))))
            elif (d1 <= 0. <= d2) or (d2 <= 0. <= d1):
                q = a[:2] + d1/(d1-d2)*(b[:2]-a[:2])
                pts.add(tuple(np.round(q, 8)))
        for a, b in zip(sorted(pts), sorted(pts)[1:]):
            if a != b:
                segments.append(LineString((a, b)))
    return segments


def signed_gap(point, sections):
    if not sections:
        return None
    boundary = union_all(sections)
    if boundary.is_empty:
        return None
    distance = boundary.distance(point)
    if any(g.contains(point) for g in polygonize(boundary)):
        return -distance
    return distance


def plane_witness(faces, foot, focus, zlevels=Z_LEVELS_M):
    """All obstacles in the selected x-y focus and several actual torso heights."""
    p = Point(foot[:2]); out = []
    for level in zlevels:
        z = foot[2]+level
        # Crop only after planar intersection to preserve local solid rings.
        sections = slices(faces, z)
        dist = signed_gap(p, sections)
        out.append({'local_z_m': z, 'segments': len(sections),
                    'segments_in_focus': sum(focus.intersects(s) for s in sections),
                    'signed_center_gap_m': dist,
                    'clearance_to_body_edge_m': None if dist is None else dist-BODY_RADIUS_M})
    return out


def aperture_witness(opening, trace, radius=BODY_RADIUS_M):
    """Prove actual side-to-side traversal with the full actor inside the aperture.

    `mouth` is the ordered pair of jambs at the opening's crossing plane.
    `polygon` is the complete opening volume's horizontal section as GeoJSON;
    `forward` declares exterior -> interior normal, not the desired next point.
    The finite plane and finite aperture are used. A route that merely arrives
    beside a wall, walks around the entire building or stays put does not count.
    """
    p0, p1 = np.asarray(opening['mouth'], dtype=float)
    mid = (p0+p1)*.5
    axis = p1-p0
    width = np.linalg.norm(axis)
    if not np.isfinite(width) or width <= 0.:
        raise ValueError('opening mouth needs two distinct finite jambs')
    axis /= width
    direction_hint = np.asarray(opening['forward'], dtype=float)
    node = np.linalg.norm(direction_hint)
    if not np.isfinite(node) or node <= 0.:
        raise ValueError('opening direction must be finite and nonzero')
    direction_hint /= node
    if abs(float(direction_hint @ axis)) > 0.005:
        raise ValueError('opening plane direction must be perpendicular to the jamb axis')
    # Use the actual round-tripped two endpoints of the wire as the plane.
    # The author normal disambiguates its sign only; the decimal WGS cut is
    # not numerically perpendicular to the pre-rounding model normal.
    unit = np.array([-axis[1], axis[0]])
    if unit @ direction_hint < 0.:
        unit = -unit
    zone = shape(opening['polygon'])
    if zone.geom_type not in ('Polygon', 'MultiPolygon') or not zone.is_valid:
        raise ValueError('opening witness geometry must be valid')
    mouth = LineString((p0, p1))
    sections = zone.intersection(mouth)
    shaped = (sections,) if sections.geom_type == 'LineString' else tuple(getattr(sections, 'geoms', ()))
    witnesses = []
    fortest = np.asarray([v[0][:2] for v in trace])
    across = (fortest-mid) @ unit
    for i, (a, b) in enumerate(zip(fortest, fortest[1:])):
        v, w = across[i], across[i+1]
        if not ((v < 0 <= w) or (v > 0 >= w)):
            continue
        tt = v/(v-w)
        q = a+tt*(b-a)
        point = Point(q)
        along = float((q-p0) @ axis)
        jamb_margin = min(along, float(width)-along)-radius
        head = float(opening['head_z_m'])
        foot_z = trace[i][0][2]*(1-tt)+trace[i+1][0][2]*tt
        end_floors = [abs(foot_z-float(z)) for z in opening['foot_z_bounds_m']]
        within_grade = (float(opening['foot_z_bounds_m'][0]) - 1e-6 <= foot_z <=
                        float(opening['foot_z_bounds_m'][1]) + 1e-6)
        # A midpoint ending on the aperture slab isn't enough: require known
        # support on both sides, beyond the body's radius before and after.
        pre, post = across[max(0, i-120):i+1], across[i+1:i+122]
        genuine_sides = (v < 0 and len(pre) and len(post)
                         and pre.min() < -radius and post.max() > radius) or (
                             v > 0 and len(pre) and len(post)
                             and pre.max() > radius and post.min() < -radius)
        on_support = all(s and s.get('kind') in ('outdoors', 'floor') for _,_,s,_ in trace[i:i+2])
        # Test actual free cross-width in the footprint. A thin wall's actor
        # may extend beyond the mouths longitudinally, onto supported ground.
        # Do not require a full disc inside the thickness of the wall itself.
        # Adjacent closed parts are checked by the structural span and native trace.
        lane_margin = max((min(Point(seg.coords[0]).distance(point),
                               Point(seg.coords[-1]).distance(point))-radius
                           for seg in shaped if seg.geom_type == 'LineString' and seg.length > 0.
                           and seg.distance(point) < 1e-8), default=None)
        passes = (jamb_margin > 0. and lane_margin is not None and lane_margin > 0. and within_grade
                  and head-foot_z >= EYE_M and genuine_sides and on_support)
        witnesses.append({'frame': i+1,'local_cross_xyz_m':[float(q[0]),float(q[1]), foot_z],
                          'direction': 'forward' if v<0 else 'reverse',
                          'finite_jamb_gap_m':jamb_margin,'mouth_line_offset_m': mouth.distance(point),
                          'aperture_cross_section_gap_m':lane_margin,
                          'headroom_above_eye_m':head-foot_z-EYE_M,
                          'nearer_floor_bound_m': min(end_floors),
                          'genuine_crossing': bool(genuine_sides), 'supported':bool(on_support),
                          'pass':bool(passes)})
    return witnesses


def audit(pack, route_path, trace_path, building, targets, half_window, ledger_path):
    m, blob = load_pack(pack)
    line, ways = local_route(route_path, m)
    trace = list(read_trace(trace_path))
    if not trace:
        raise ValueError('empty native trace')
    points = np.asarray([e[0] for e in trace])
    frame_cumulative_m = np.r_[0., np.cumsum(np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1))]
    distances = np.asarray([line.project(Point(p[:2])) for p in points])
    segment_cumulative_m = np.r_[0., np.cumsum(np.linalg.norm(np.diff(np.asarray(line.coords), axis=0), axis=1))]
    rows = []
    for s in targets:
        s = float(s)
        if not 0. <= s <= line.length:
            raise ValueError('station lies outside the recorded route')
        station = line.interpolate(s)
        scope = station.buffer(half_window)
        faces, materials = model_faces(m, blob, building, scope)
        nearest = int(np.argmin(np.abs(distances-s)))
        i = max(0, bisect_right(segment_cumulative_m, s)-1)
        foot = points[nearest]
        horizontal_error = station.distance(Point(foot[:2]))
        reached = abs(float(distances[nearest]-s)) <= MOVEMENT_LIMIT_M
        # Also report a fixed centreline at the identical z. Changing the
        # rendered columns vs steering onto a witnessed opening are separable.
        fixed = np.array([station.x, station.y, foot[2]])
        rows.append({'route_station_m':s, 'benchmark_xy_m':[station.x,station.y],
                     'segment':i, 'source_way':ways[i] if ways else None,
                     'nearest_native_frame':nearest+1, 'native_cross_track_from_fixture_point_m':horizontal_error,
                     'native_frame_distance_from_start_m':float(frame_cumulative_m[nearest]),
                     'native_projected_route_station_m':float(distances[nearest]),
                     'native_reached_station':bool(reached), 'native_foot_xyz_m':foot.tolist(),
                     'native_semantics':trace[nearest][1:], 'localized_model_faces':{
                         lod: {'n': len(f), 'materials':dict(materials[lod]),
                               'frozen_route_column':plane_witness(f,fixed,scope),
                               'nearest_actual_foot_column':plane_witness(f,foot,scope) if reached else None}
                         for lod,f in faces.items()}})
    openings = {} if ledger_path is None else {
        e['id']:aperture_witness(e,trace) for e in json.loads(ledger_path.read_bytes())['openings']}
    result = {'pack_sha256':sha(pack/'twin.pack'),'manifest_sha256':sha(pack/'manifest.json'),
              'route_sha256':sha(route_path),'native_trace_sha256':sha(trace_path),
              'ledger_sha256':sha(ledger_path) if ledger_path else None,
              'route_m':line.length,'native_frames':len(trace),'native_final':trace[-1],
              'station_reach_m':[float(distances.min()),float(distances.max())],
              'max_horizontal_move_per_frame_m':max(np.diff(frame_cumulative_m),default=0.),
              'teleport_in_default_60hz_motion':bool(any(np.diff(frame_cumulative_m)>MOVEMENT_LIMIT_M)),
              'geometry_note':'Quantized renderer witnesses at the declared selected model, not survey accuracy or an automatic collider source.',
              'body_radius_m':BODY_RADIUS_M,'eye_m':EYE_M,'z_levels_above_foot_m':Z_LEVELS_M,
              'sites':rows,'aperture_crossings':openings}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pack',type=Path)
    p.add_argument('route',type=Path)
    p.add_argument('trace',type=Path)
    p.add_argument('--building',default='仙林/圆楼')
    p.add_argument('--at',type=float,action='append',required=True)
    p.add_argument('--window',type=float,default=4.)
    p.add_argument('--aperture-ledger',type=Path)
    a=p.parse_args()
    r=audit(a.pack,a.route,a.trace,a.building,a.at,a.window,a.aperture_ledger)
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=='__main__':
    main()

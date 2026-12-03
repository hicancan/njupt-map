"""Adapt authored campus space and its shared vertical datum to Wayfind."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from hashlib import sha256
import json

from shapely.geometry import LineString, Point, shape
from shapely.ops import transform
from wayfind_graph import IndoorPolicy, with_indoor

from .authored import M_TO_WGS, WGS_TO_M, _local, origin_of
from .storey_levels import floor_index, storey_layout
from ..twin.ground import mapped_terrain

# These are tolerances for this model, not verified step-free access dimensions.
MAX_GRADE_GAP_M = .30
MAX_PERIMETER_GAP_M = .25
MAX_OUTDOOR_JOIN_M = .35
XY_ROUNDING_M = .018  # Graph WGS84 coordinates are quantized to seven decimals.
CORRIDOR_SIMPLIFY_M = .20
CORRIDOR_CLEARANCE_M = .24 + XY_ROUNDING_M  # Default walking radius plus wire rounding.


def _by_parent(features):
    groups = defaultdict(list)
    for feature in features:
        groups[feature['properties']['parent']].append(feature)
    return groups


def plan_inputs(layers, outdoor, map_dir):
    """Provide only located floors, authored thresholds and observed geometry."""
    buildings = {f['properties']['id']: f for f in layers['buildings']}
    rooms = {f['properties']['id']: f for f in layers['rooms']}
    room_groups = _by_parent(layers['rooms'])
    core_groups = _by_parent(layers['cores'])
    door_groups = defaultdict(list)
    for d in layers['room_doors']:
        p = d['properties']
        room = p.get('parent')
        if (room not in rooms or not p['id'].startswith(room + '/door/') or
                not d.get('geometry') or d['geometry']['type'] != 'Point'):
            raise ValueError(f"{p['id']}: a room door must be a point with a canonical room parent")
        door_groups[room].append(d['geometry']['coordinates'])

    origin = origin_of(layers)
    local = lambda geom: _local(geom, origin)
    campus = local(shape(layers['campuses'][0]['geometry']))
    terrain, _ = mapped_terrain(map_dir, layers, local, campus.buffer(250.))
    if not terrain.active:
        raise ValueError('indoor routing requires the authored terrain datum')

    def grade(lng, lat):
        x, y = WGS_TO_M(lng, lat)
        return terrain.ground(x - origin[0], y - origin[1])

    floors, by_floor, footprints, profiles, omitted = [], {}, {}, {}, {}
    observed_buildings = set()
    for plate in layers['floor_plates']:
        floor = plate['properties']['parent']
        bid, _, label = floor.rpartition('/')
        building = buildings[bid]
        p = building['properties']
        level = floor_index(label, p)
        if level is None:
            raise ValueError(f'{floor}: a plate must reference a real floor')
        observed_buildings.add(bid)
        heights = p.get('storey_heights_m')
        if level < 1 or heights is None:
            omitted[floor] = 'no_walking_surface_profile'
            continue
        if bid not in profiles:
            base, _ = terrain.grade_range(local(shape(building['geometry'])))
            profiles[bid] = (base, storey_layout(p['levels'], p['height_m'], authored=heights))
        base, offsets = profiles[bid]
        if (bid, level) in by_floor:
            raise ValueError(f'{floor}: more than one plate')
        floor_rooms = []
        for f in room_groups[floor]:
            rid = f['properties']['id']
            r = {'id': rid, 'geometry': f['geometry']}
            if rid in door_groups:
                # Where a threshold is authored, do not add unverified alternatives.
                r['doors'] = door_groups[rid]
            floor_rooms.append(r)
        cores = [{'id': f['properties']['id'], 'kind': f['properties']['kind'], 'geometry': f['geometry'],
                  **({'shaft': f['properties']['shaft']} if 'shaft' in f['properties'] else {})}
                 for f in core_groups[floor]]
        data = {'building': bid, 'level': level, 'height_m': base + offsets[level - 1][0],
                'plate': plate['geometry'], 'rooms': floor_rooms, 'cores': cores}
        by_floor[bid, level] = data
        floors.append(data)
        footprints[bid, level] = local(shape(plate['geometry']))

    entries, entry_audit = [], {}
    for e in layers['entrances']:
        p = e['properties']
        bid = p['parent']
        if bid not in observed_buildings:
            continue
        eid = p['id']
        level = p.get('level', 1)
        if type(level) is not int or level == 0:
            raise ValueError(f'{eid}: an interior entrance level must be a nonzero integer')
        a = entry_audit[eid] = {'building': bid, 'level': level}
        floor = by_floor.get((bid, level))
        if floor is None:
            a['reason'] = 'no_ground_floor_plate_or_profile' if level == 1 else 'no_entrance_floor_plate_or_profile'
            continue
        road = outdoor['entrances'][eid]
        pos = e['geometry']['coordinates']
        road_pos = outdoor['nodes'][road][:2]
        point, road_point = local(Point(pos)), local(Point(road_pos))
        road_join = point.distance(road_point)
        floor_z = floor['height_m']
        grade_gap = abs(grade(*pos) - floor_z)
        road_grade_gap = abs(grade(*road_pos) - floor_z)
        rim_gap = point.distance(footprints[bid, level].boundary)
        a.update(grade_gap_m=round(grade_gap, 6), road_grade_gap_m=round(road_grade_gap, 6),
                 perimeter_gap_m=round(rim_gap, 6), outdoor_join_m=round(road_join, 6))
        if rim_gap > MAX_PERIMETER_GAP_M:
            a['reason'] = 'not_on_authored_plate_perimeter'
        elif not terrain.domain.covers(point) or not terrain.domain.covers(road_point):
            a['reason'] = 'outside_controlled_terrain'
        elif max(grade_gap, road_grade_gap) > MAX_GRADE_GAP_M:
            a['reason'] = 'no_authored_at_grade_connection'
        elif road_join > MAX_OUTDOOR_JOIN_M:
            a['reason'] = 'no_coincident_authored_road_node'
        else:
            entries.append({'id': eid, 'building': bid, 'level': level, 'position': pos, 'outdoor_node': road})

    return floors, entries, grade, entry_audit, omitted


def _canonical_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')


def route_labels(graph, entities):
    """Use common display names without changing keys or destination lookup."""
    def name(props):
        value = props.get('name')
        return value.strip() if isinstance(value, str) else ''

    def building_name(target):
        if common := name(entities[target]['properties']):
            return common
        serial = target.rsplit('/', 1)[-1]
        return f'未命名建筑 {serial}' if serial.isascii() and serial.isdecimal() else '未命名建筑'

    entrances = Counter(entities[target]['properties'].get('parent') for target in graph['targets']
                        if entities[target]['properties'].get('kind') == 'entrance')
    labels = {}
    for target in sorted(graph['targets']):
        props = entities[target]['properties']
        kind, label = props.get('kind'), name(props)
        if kind == 'room':
            building = graph['nodes'][graph['targets'][target][0]][4]
            label = f'{building_name(building)}-{label}' if label else f'{building_name(building)}未命名房间'
        elif kind == 'building':
            label = building_name(target)
        elif kind == 'entrance' and not label:
            parent = building_name(props['parent'])
            label = f'{parent}{" " if parent.startswith("未命名建筑 ") else ""}入口'
            ordinal = target.rsplit('/', 1)[-1]
            if entrances[props['parent']] > 1 and ordinal.isascii() and ordinal.isdecimal():
                label = f'{label} {ordinal}'
        labels[target] = label or {'area': '未命名区域', 'floor': '未命名楼层'}.get(kind, '未命名地点')
    return labels


def outdoor_digest(outdoor, combined):
    """Verify the new version leaves each legacy outdoor record and ordering untouched."""
    n, e = len(outdoor['nodes']), len(outdoor['edges'])
    legacy = dict(outdoor,
                  nodes=[node[:2] for node in combined['nodes'][:n]],
                  edges=[edge[:5] for edge in combined['edges'][:e]],
                  shapes=combined['shapes'][:e],
                  names=combined['names'][:len(outdoor['names'])],
                  flags=combined['flags'],
                  landmarks=combined['landmarks'],
                  entrances=combined['entrances'],
                  targets={k: v for k, v in combined['targets'].items() if k in outdoor['targets']})
    baseline = _canonical_bytes(legacy)
    if baseline != _canonical_bytes(outdoor) or any(node[2] != 0 for node in combined['nodes'][:n]):
        raise ValueError('indoor graph changed the legacy outdoor topology')
    return sha256(baseline).hexdigest()


def validate_indoor(outdoor, graph, floors, qa, grade):
    """Check serialized traversals, boundaries, floor changes and room reachability."""
    nodes, edges, shapes = graph['nodes'], graph['edges'], graph['shapes']
    if len(edges) != len(shapes):
        raise ValueError('route edges and geometries are not parallel')
    floor_index_by_key = {(f['building'], f['level']): f for f in floors}
    walkable = {(f['building'], f['level']): transform(WGS_TO_M, shape(f['walkable'])).buffer(XY_ROUNDING_M)
                for f in qa['floors']}
    eligible_cores = {}
    for key, f in floor_index_by_key.items():
        for kind in ('stairs', 'lift'):
            eligible_cores[key, kind] = [transform(WGS_TO_M, shape(c['geometry']))
                                          for c in f['cores'] if c['kind'] == kind]
    for node in nodes:
        if node[2]:
            floor = floor_index_by_key.get((node[4], node[2]))
            if floor is None or abs(node[3] - floor['height_m']) > .001:
                raise ValueError('indoor node is not at its authored walking elevation')
    adj = [[] for _ in nodes]
    reviewed = Counter()
    outdoor_edges = len(outdoor['edges'])
    road_nodes = len(outdoor['nodes'])
    for i, (a, b, metres, flags, _name, kind) in enumerate(edges):
        if flags & graph['flags']['walk']:
            adj[a].append(b)
            adj[b].append(a)
        if i < outdoor_edges:
            continue
        u, v = nodes[a], nodes[b]
        lu, lv = u[2], v[2]
        bu, bv = (u[4] if lu else None), (v[4] if lv else None)
        if (lu and (bu, lu) not in floor_index_by_key) or (lv and (bv, lv) not in floor_index_by_key):
            raise ValueError(f'route edge {i} has no authored walking surface')
        if not flags & graph['flags']['walk'] or flags & graph['flags']['bike'] or metres < 0:
            raise ValueError(f'route edge {i} has invalid indoor weight or modes')
        if lu == lv:
            if bu != bv or kind not in {'path', 'door'}:
                raise ValueError(f'route edge {i} joins different floor contexts')
            if lu:
                points = [u[:2], *(row[:2] for row in shapes[i]), v[:2]]
                projected = [WGS_TO_M(*p) for p in points]
                track = LineString(projected) if any(p != projected[0] for p in projected[1:]) else Point(projected[0])
                key = bu, lu
                allowed = walkable[key] if kind == 'path' else walkable[key].buffer(.25)
                if not allowed.covers(track):
                    raise ValueError(f'route edge {i} goes off its walking surface: {key!r}, {kind}')
            elif kind != 'path':
                raise ValueError(f'outdoor approach edge {i} must use the road')
        elif lu == 0 or lv == 0:
            exterior, interior = (u, v) if lu == 0 else (v, u)
            if (kind != 'door' or abs(exterior[3] - interior[3]) > .001
                    or abs(grade(*exterior[:2]) - interior[3]) > MAX_GRADE_GAP_M + .001):
                raise ValueError(f'route edge {i} is not an at-grade threshold')
        else:
            if kind not in {'stairs', 'lift'} or bu != bv:
                raise ValueError(f'route edge {i} changes floor outside a stair or lift')
            for node, key in ((u, (bu, lu)), (v, (bv, lv))):
                loc = Point(WGS_TO_M(*node[:2]))
                if not any(c.distance(loc) <= XY_ROUNDING_M for c in eligible_cores[key, kind]):
                    raise ValueError(f'route edge {i} changes floor away from a {kind} core')
        reviewed[kind] += 1

    reach, pending = {0}, deque([0])
    while pending:
        for node in adj[pending.popleft()]:
            if node not in reach:
                pending.append(node)
                reach.add(node)
    targets = graph['room_targets']
    for room in targets:
        candidates = graph['targets'][room]
        if not candidates or any(n < road_nodes or n not in reach for n in candidates):
            raise ValueError(f'{room}: every published room threshold must reach the campus component')
        building, level = qa['rooms'][room]['building'], qa['rooms'][room]['level']
        if any(nodes[n][2] != level or nodes[n][4] != building for n in candidates):
            raise ValueError(f'{room}: a room door is not on the authored floor')
    return {
        'passed': True,
        'modeled_floors': len(floors),
        'modeled_rooms': len(qa['rooms']),
        'reachable_rooms': len(targets),
        'room_door_nodes': sum(len(graph['targets'][rid]) for rid in targets),
        'room_exclusions': dict(Counter(q['reason'] for rid, q in qa['rooms'].items()
                                        if rid not in targets)),
        'indoor_edges': dict(reviewed),
        'outdoor_legacy_sha256': outdoor_digest(outdoor, graph),
        'detail': 'schematic; not surveyed or an evacuation or accessibility guide',
    }


def compile_indoor(outdoor, layers, map_dir):
    floors, entries, grade, entry_audit, omitted = plan_inputs(layers, outdoor, map_dir)
    graph, qa = with_indoor(outdoor, floors, entries, to_metric=WGS_TO_M, from_metric=M_TO_WGS,
                            outdoor_height=grade,
                            policy=IndoorPolicy(entrance_tolerance_m=MAX_PERIMETER_GAP_M,
                                                max_road_link_m=MAX_OUTDOOR_JOIN_M,
                                                corridor_simplify_m=CORRIDOR_SIMPLIFY_M,
                                                corridor_clearance_m=CORRIDOR_CLEARANCE_M))
    for item in qa['entrances']:
        entry_audit[item['id']].update(item)
    qa['entrances'] = entry_audit
    qa['omitted_floors'] = omitted
    qa['summary'] = validate_indoor(outdoor, graph, floors, qa, grade)
    qa['summary']['simplification'] = qa['simplification']
    qa['summary']['entrances'] = dict(Counter(e.get('reason', 'at_grade_connection')
                                             for e in entry_audit.values()))
    return graph, qa

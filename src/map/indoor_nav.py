"""Adapt authored campus space and its shared vertical datum to Wayfind."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
from math import isfinite

from shapely.geometry import LineString, Point, shape
from shapely.ops import transform
from wayfind_graph import IndoorPolicy, with_indoor

from .authored import M_TO_WGS, WGS_TO_M, project_local, origin_of
from .openings import opening, room_access_points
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


def place_arrivals(places, buildings):
    """Explicit corridor-side points for existing place IDs, not room interiors.

    A point is eligible only on its stated floor and inside its building. A
    floor without a walking plate (or not connected to the campus component)
    cannot turn these observations into a published route.
    """
    groups = defaultdict(list)
    for f in places:
        p = f['properties']
        if 'corridor_arrivals' not in p:
            continue
        floor = p.get('parent', '')
        if not isinstance(floor, str):
            raise ValueError(f"{p['id']}: expected a building floor ID")
        bid, _, label = floor.rpartition('/')
        b = buildings.get(bid)
        if b is None or floor_index(label,b['properties']) is None:
            raise ValueError(f"{p['id']}: corridor arrivals require an explicit building floor")
        pairs = p['corridor_arrivals']
        def point(x):
            return (isinstance(x,list) and len(x)==2 and
                    all(type(v) in (int,float) and isfinite(v) for v in x) and
                    -180<=x[0]<=180 and -90<=x[1]<=90)
        if (not isinstance(pairs,list) or not pairs or any(
                not isinstance(pair,dict) or pair.keys()!={'threshold','stand'} or
                not point(pair['threshold']) or not point(pair['stand']) for pair in pairs)):
            raise ValueError(f"{p['id']}: invalid corridor threshold and standing point")
        thresholds=[pair['threshold'] for pair in pairs]
        stands=[pair['stand'] for pair in pairs]
        if any(len({tuple(x) for x in pts})!=len(pts) for pts in (thresholds,stands)):
            raise ValueError(f"{p['id']}: duplicate corridor arrival")
        shell = shape(b['geometry'])
        if any(not shell.covers(Point(x)) for x in thresholds+stands):
            raise ValueError(f"{p['id']}: a corridor arrival is outside its building")
        groups[floor].append({'id':p['id'], 'doors':stands, 'thresholds':thresholds})
    return groups


def on_shared_surface(terminals, plate, excluded):
    """Never use the solver's nearest-point repair as proof of a marked stance.

    A door centre and a stop looking at that door are different facts. The
    latter and the entire standing body must already fit; the hinge/threshold
    is *not* submitted as a graph node. No projection, new opening or step.
    """
    if not terminals:
        return []
    from shapely.ops import unary_union
    walkable=transform(WGS_TO_M,shape(plate)).difference(unary_union(
        [transform(WGS_TO_M,shape(g)) for g in excluded]))
    result=[]
    for record in terminals:
        for raw, stop in zip(record['thresholds'],record['doors'],strict=True):
            jamb, foot=Point(WGS_TO_M(*raw)),Point(WGS_TO_M(*stop))
            dist=jamb.distance(foot)
            if (not walkable.covers(foot.buffer(CORRIDOR_CLEARANCE_M))
                    or jamb.distance(walkable.boundary)>MAX_PERIMETER_GAP_M
                    or not (CORRIDOR_CLEARANCE_M < dist <= 2.5)):
                raise ValueError(f"{record['id']}: uncorroborated corridor-side stance")
            sight=LineString((foot.coords[0],jamb.coords[0]))
            # The walking endpoint is the actual stand. Its short view toward
            # the jamb must stay in the same shared strip up to one body radius.
            near=sight.interpolate(dist-CORRIDOR_CLEARANCE_M)
            if not walkable.covers(LineString((foot.coords[0],near.coords[0]))):
                raise ValueError(f"{record['id']}: stance is across a wall or cutout")
        result.append({'id':record['id'], 'doors':record['doors']})
    return result


def plan_inputs(layers, outdoor, map_dir):
    """Provide only located floors, authored thresholds and observed geometry."""
    buildings = {f['properties']['id']: f for f in layers['buildings']}
    rooms = {f['properties']['id']: f for f in layers['rooms']}
    room_groups = _by_parent(layers['rooms'])
    place_groups = place_arrivals(layers.get('places', ()), buildings)
    core_groups = _by_parent(layers['cores'])
    door_groups = room_access_points(layers['room_doors'], rooms)

    origin = origin_of(layers)
    local = lambda geom: project_local(geom, origin)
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
        # Location is separate from reachability; never invent room footprints.
        cores = [{'id': f['properties']['id'], 'kind': f['properties']['kind'], 'geometry': f['geometry'],
                  **({'shaft': f['properties']['shaft']} if 'shaft' in f['properties'] else {})}
                 for f in core_groups[floor]]
        cutouts = [r['geometry'] for r in floor_rooms] + [c['geometry'] for c in cores]
        floor_rooms.extend(on_shared_surface(place_groups.get(floor, ()), plate['geometry'], cutouts))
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
        descriptor = opening(e)
        if descriptor and descriptor.get('closed', False):
            a['reason'] = 'registered_opening_closed'
            continue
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


def separate_place_targets(graph, qa, named_places, outdoor):
    """Keep graph/2 room_targets for rooms, and general targets for public POIs.

    The upstream geometry solver uses one explicit terminal primitive. Its
    reachability result applies to either entity kind, but a shared meeting
    facility must never be recast as a second, fictitious room in wire data.
    """
    qa['places'] = {k: qa['rooms'].pop(k) for k in sorted(named_places) if k in qa['rooms']}
    live = named_places.intersection(graph['room_targets'])
    if live.intersection(outdoor['targets']):
        raise ValueError('an indoor place arrival would overwrite an existing outdoor target')
    if live:
        graph['room_targets'] = [k for k in graph['room_targets'] if k not in live]
        graph['stats']['indoor_rooms'] = len(graph['room_targets'])
    return live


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
    actual_places = qa.get('places', {})
    place_targets = set(actual_places).intersection(graph['targets'])
    terminals = {**qa['rooms'], **actual_places}
    for room in (*targets, *sorted(place_targets)):
        candidates = graph['targets'][room]
        if not candidates or any(n < road_nodes or n not in reach for n in candidates):
            raise ValueError(f'{room}: every published room threshold must reach the campus component')
        building, level = terminals[room]['building'], terminals[room]['level']
        if any(nodes[n][2] != level or nodes[n][4] != building for n in candidates):
            raise ValueError(f'{room}: a room door is not on the authored floor')
    return {
        'passed': True,
        'modeled_floors': len(floors),
        'modeled_rooms': len(qa['rooms']),
        'reachable_rooms': len(targets),
        'room_door_nodes': sum(len(graph['targets'][rid]) for rid in targets),
        'reachable_named_places': len(place_targets),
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
    named = {f['properties']['id']:f['properties']['corridor_arrivals'] for f in layers.get('places', ())
             if 'corridor_arrivals' in f['properties']}
    live_places=separate_place_targets(graph, qa, set(named), outdoor)
    for pid in live_places:
        stands=[Point(WGS_TO_M(*r['stand'])) for r in named[pid]]
        for idx in graph['targets'][pid]:
            published=Point(WGS_TO_M(*graph['nodes'][idx][:2]))
            if min(x.distance(published) for x in stands)>XY_ROUNDING_M:
                raise ValueError(f"{pid}: public place endpoint drifted from its authored stance")
    for item in qa['entrances']:
        entry_audit[item['id']].update(item)
    qa['entrances'] = entry_audit
    qa['omitted_floors'] = omitted
    qa['summary'] = validate_indoor(outdoor, graph, floors, qa, grade)
    qa['summary']['simplification'] = qa['simplification']
    qa['summary']['entrances'] = dict(Counter(e.get('reason', 'at_grade_connection')
                                             for e in entry_audit.values()))
    return graph, qa

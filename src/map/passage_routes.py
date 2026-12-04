"""Reconcile an already-noded outdoor graph with authored structure openings.

All geometry below is metric. Inputs are the semantic envelopes and clear aperture
polygons, not visual paving, a building name, an OSM tag, or inferred air under
a roof. Nothing here moves the authored linework or relaxes runtime collision.
"""
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import product
from math import ceil, isfinite
import json

from shapely.geometry import LineString, Point, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

# Twinview's default pedestrian radius plus allowance for 7-decimal WGS84 and
# the packed obstacle grid. Route construction is conservative, not a collider.
BODY_RADIUS_M = .24
WIRE_ALLOWANCE_M = .025
MODEL_ROUNDING_M = .012
CLEARANCE_M = BODY_RADIUS_M + WIRE_ALLOWANCE_M
# Construction tolerance for an authored *at-grade* opening, NOT a step limit.
GROUND_MATCH_M = .05


@dataclass(frozen=True)
class Opening:
    id: str
    polygon: object
    ground_m: float
    ground_max_m: float | None = None
    role: str | None = None

    def supports(self, z):
        upper = self.ground_m if self.ground_max_m is None else self.ground_max_m
        return z is not None and isfinite(z) and self.ground_m - GROUND_MATCH_M <= z <= upper + GROUND_MATCH_M


@dataclass(frozen=True)
class Structure:
    id: str
    footprint: object
    openings: tuple = ()


def _parts(geometry, kind):
    if not geometry.is_empty:
        if geometry.geom_type == kind:
            yield geometry
        elif hasattr(geometry, "geoms"):
            for item in geometry.geoms:
                yield from _parts(item, kind)


def _xy(point):
    return (point.x, point.y)


def _contains_line_interior(line, polygon):
    return not polygon.is_empty and not line.relate_pattern(polygon, "F********")


def _route(a, b, forbidden):
    """Shortest visible path around solid corners within a local obstacle set."""
    if a == b:
        return (a,)
    straight = LineString((a, b))
    if not _contains_line_interior(straight, forbidden):
        return (a, b)
    corners = set()
    inner = forbidden.buffer(-1.e-7)
    for p in _parts(forbidden, "Polygon"):
        for ring in (p.exterior, *p.interiors):
            corners.update(ring.coords[:-1])
    coords = [a, b, *sorted(corners - {a, b})]
    visited = set()
    heap = [(0., (0,))]
    while heap:
        cost, indices = heappop(heap)
        last = indices[-1]
        if last == 1:
            return tuple(coords[i] for i in indices)
        if last in visited:
            continue
        visited.add(last)
        for j, point in enumerate(coords):
            if j in visited:
                continue
            segment = LineString((coords[last], point))
            if not _contains_line_interior(segment, inner):
                heappush(heap, (cost + segment.length, (*indices, j)))
    return None


class _Site:
    def __init__(self, structure, support_at, clearance):
        if (not structure.id or structure.footprint.geom_type not in ("Polygon", "MultiPolygon")
                or structure.footprint.is_empty or not structure.footprint.is_valid):
            raise ValueError(f'{structure.id}: invalid routing footprint')
        self.id = structure.id
        self.footprint = structure.footprint
        self.openings = []
        used = set()
        for op in sorted(structure.openings, key=lambda o: o.id):
            if (op.id in used or not op.id or not isfinite(op.ground_m)
                    or op.role not in (None, "through", "entrance")
                    or (op.ground_max_m is not None and (not isfinite(op.ground_max_m) or op.ground_max_m < op.ground_m))
                    or op.polygon.geom_type != "Polygon" or not op.polygon.is_valid
                    or op.polygon.is_empty or not self.footprint.intersects(op.polygon)):
                raise ValueError(f'{self.id}/{op.id}: invalid or duplicated opening')
            used.add(op.id)
            # Do not shrink the opening polygon around the mouths: a body whose
            # centre stands just beyond a mouth still clears the side walls.
            # Wire polygons independently round the aperture and envelope.
            # Heal sub-centimetre mouth mismatch, then *add* that same amount
            # to wall clearance so this cannot make a narrow opening pass.
            aperture = op.polygon.buffer(MODEL_ROUNDING_M, join_style=2)
            solid = self.footprint.difference(aperture).buffer(clearance + MODEL_ROUNDING_M, join_style=2)
            for free in _parts(self.footprint.intersection(aperture).difference(solid), "Polygon"):
                contact = free.buffer(1.e-7).intersection(self.footprint.boundary)
                mouths = tuple(p for p in _parts(contact, "LineString") if p.length > .001)
                if (len(mouths) < (2 if op.role == "through" else 1)
                        or (op.role == "entrance" and len(mouths) != 1)):
                    continue
                centre = free.centroid if free.covers(free.centroid) else free.representative_point()
                # The declared elevation references the aperture centre. An
                # approach can be sloped; its actual support must exist but
                # need not equal this one elevation at every mouth.
                if support_at and not op.supports(support_at(centre.x, centre.y)):
                    continue
                self.openings.append((op.id, free, centre, mouths, solid, op))
        self.blocked = self.footprint.buffer(clearance, join_style=2)

    def choices(self, through):
        return [o for o in self.openings if not through or (len(o[3]) >= 2 and o[5].role != "entrance")]


def _samples(line):
    n = max(1, ceil(line.length / .10))
    return (_xy(line.interpolate(k/n, normalized=True)) for k in range(n + 1))


def reconcile(outdoor, structures, *, project, unproject, support_at=None, support_area=None,
              clearance=CLEARANCE_M):
    """Return the same graph with adjusted edge traces and an audit.

    Run after Wayfind's intersection/snap stage. Shared interior junctions move
    once, to an opening; originally unrelated paths must not become junctions
    just because the detours share an opening. A segment with no valid passage
    loses its through connection. Targets may rebind only to a unique
    retained approach on an original arm.
    The authored support_area is a metric Polygon/MultiPolygon; support_at
    supplies the height in the same datum as the registered openings.
    """
    # Stay a full pedestrian radius inside the terrain's support boundary.
    # A centreline on the edge of a hole does not sustain the walking body.
    walkable_area = support_area.buffer(-BODY_RADIUS_M) if support_area is not None else None
    dry = prep(walkable_area) if walkable_area is not None else None

    def supported(line):
        # For authored terrain a polygon covers test is exact: sampling alone
        # could miss a short unsupported interval between adjacent probes.
        if dry is not None:
            return dry.covers(line)
        return support_at is None or all(
            (z := support_at(*p)) is not None and isfinite(z) for p in _samples(line)
        )

    sites = [_Site(s, support_at, clearance) for s in sorted(structures, key=lambda s: s.id)]
    if len({s.id for s in sites}) != len(sites):
        raise ValueError('duplicate structure routing id')
    if not sites or not outdoor['edges']:
        return outdoor, {'diverted': [], 'blocked': []}
    tree = STRtree([s.blocked for s in sites])
    original = [tuple(project(*c[:2])) for c in outdoor['nodes']]
    xy = original.copy()
    choices = {}
    incident = {}
    for a, b, *_ in outdoor['edges']:
        incident.setdefault(a, []).append((a, b))
        incident.setdefault(b, []).append((a, b))

    def encode(c):
        return [round(v, 7) for v in unproject(*c)]

    def node_coord(n):
        return encode(xy[n]) if xy[n] != original[n] else outdoor['nodes'][n]

    def crossing(a, b):
        old = LineString((original[a], original[b]))
        current = LineString((xy[a], xy[b]))
        # Query the swept envelope as a vertex may have moved away from its old edge.
        near = sorted(map(int, tree.query(old.union(current).envelope)))
        crossed = [j for j in near if (_contains_line_interior(old, sites[j].footprint)
                                       or _contains_line_interior(current, sites[j].footprint))]
        return old, current, near, crossed

    edges, shapes = [], []
    audit = {'diverted': [], 'blocked': [], 'target_approaches': []}
    tail_for = {}

    def retain_tails(a, b, current, mask, metadata):
        # Keep the walkable approaches on each outside arm, but never add a
        # link across the unverified interior. An approach tip has no turn.
        for endpoint, other in ((a, b), (b, a)):
            start = Point(xy[endpoint])
            if mask.covers(start):
                continue
            approaches = current.difference(mask)
            if walkable_area is not None:
                approaches = approaches.intersection(walkable_area)
            for part in _parts(approaches, "LineString"):
                if part.distance(start) > 1.e-7:
                    continue
                cs = list(part.coords)
                if Point(cs[-1]).distance(start) < Point(cs[0]).distance(start):
                    cs.reverse()
                if Point(cs[-1]).distance(start) < .055:
                    break
                # Pull the clip endpoint back inside free space for WGS
                # quantization; never move even a short tail into a wall.
                tail = LineString(cs)
                end = _xy(tail.interpolate(tail.length - .02))
                coord = encode(end)
                tip = tuple(project(*coord))
                tail = LineString((tuple(project(*nodes[endpoint])), tip))
                if _contains_line_interior(tail, mask.buffer(-.015)) or not supported(tail):
                    break
                n = len(nodes)
                nodes.append(coord)
                xy.append(tip)
                edges.append([endpoint, n, round(tail.length, 3), *metadata])
                shapes.append([nodes[endpoint], nodes[n]])
                tail_for.setdefault(other, set()).add(n)
                break
    def best_route(a, b, old, near, crossed):
        available = []
        for j in crossed:
            site = sites[j]
            if any(n in choices and j not in choices[n] and site.footprint.contains(Point(xy[n]))
                   for n in (a, b)):
                available.append(())  # unpinned internal vertex stays cut
                continue
            pinned = [choices[n][j] for n in (a, b) if j in choices.get(n, {})]
            if pinned and any(o != pinned[0] for o in pinned[1:]):
                available.append(())
                continue
            through = all(not site.footprint.covers(Point(p)) for p in (original[a], original[b]))
            available.append((pinned[0],) if pinned else site.choices(through))
        chosen = None
        rejected_support = False
        for selection in product(*available):
            marks = [(old.project(o[2]), sites[j].id, _xy(o[2]))
                     for j, o in zip(crossed, selection, strict=True)
                     if not any(o[1].covers(Point(xy[n])) for n in (a, b))]
            anchors = (xy[a], *(mark[2] for mark in sorted(marks)), xy[b])
            # Include any neighbouring solid the detour could now touch.
            bbox = LineString(anchors).envelope.buffer(clearance * 2).envelope
            selected = dict(zip(crossed, selection, strict=True))
            covered = sorted(set(near) | set(map(int, tree.query(bbox))))
            mask = unary_union([selected[j][4] if j in selected else sites[j].blocked for j in covered])
            if mask.contains(Point(xy[a])) or mask.contains(Point(xy[b])):
                continue
            pieces = [_route(u, v, mask) for u, v in zip(anchors, anchors[1:])]
            if any(p is None for p in pieces):
                continue
            path = tuple(item for piece in pieces for item in piece[:-1]) + (anchors[-1],)
            path = tuple(p for i, p in enumerate(path) if not i or p != path[i-1])
            if len(path) < 2:
                continue
            geo = [node_coord(a), *(encode(c) for c in path[1:-1]), node_coord(b)]
            packed = LineString(tuple(project(*p)) for p in geo)
            if packed.length <= 0:
                continue
            if not supported(packed):
                rejected_support = True
                continue
            compatible = True
            for j in map(int, tree.query(packed)):
                obstacle = selected[j][4] if j in selected else sites[j].blocked
                if _contains_line_interior(packed, obstacle.buffer(-.015)):
                    compatible = False
                    break
                if j in selected and support_at:
                    # Check the actual encoded track, not merely the reference
                    # elevation. It may be a ramp, but cannot span absent support.
                    for part in _parts(packed.intersection(sites[j].footprint), "LineString"):
                        if any(not selected[j][5].supports(support_at(*p)) for p in _samples(part)):
                            compatible = False
                            rejected_support = True
                            break
                if not compatible:
                    break
            if not compatible:
                continue
            # If routing skirted the narrow strip to reach the centre, both
            # original exterior arms still have to use different actual mouths.
            valid = True
            for j, o in selected.items():
                p0, p1 = map(Point, (original[a], original[b]))
                if any(sites[j].footprint.covers(p) for p in (p0, p1)):
                    continue
                used = [m for m in o[3] if packed.distance(m) <= WIRE_ALLOWANCE_M]
                if len(used) < 2:
                    valid = False
                    break
            if not valid:
                continue
            score = (packed.length, tuple(o[0] for o in selection), geo)
            if chosen is None or score < chosen:
                chosen = score
        return chosen, rejected_support

    # An OSM vertex can be inside an envelope, splitting a crossing into two
    # or more arms. Pick one common anchor based on supported *complete arms*,
    # not the vertex's closest opening (which would pin every arm to it).
    movable = {}
    for n, coord in enumerate(original):
        point = Point(coord)
        contained = [int(j) for j in tree.query(point) if sites[int(j)].footprint.contains(point)]
        if not contained:
            continue
        proposals = []
        for j in contained:
            for option in sites[j].choices(False):
                if len(incident.get(n, ())) < 2 and not option[1].covers(point):
                    continue  # don't silently move a terminal target
                anchor = point if option[1].covers(point) else option[2]
                pins = {}
                for k in contained:
                    matches = [o for o in sites[k].choices(False) if o[1].covers(anchor)]
                    if not matches:
                        break
                    pins[k] = option if j == k else matches[0]
                else:
                    proposals.append((_xy(anchor), pins))
        if not proposals:
            continue
        unique = {(c, tuple((j, o[0]) for j, o in sorted(pins.items()))): (c, pins)
                  for c, pins in proposals}
        movable[n] = [unique[key] for key in sorted(unique)]
        movable[n].insert(0, (coord, {}))  # can remain a cut, not a relocated target

    pending = set(movable)
    while pending:
        component, stack = [], [min(pending)]
        pending.remove(stack[0])
        for n in stack:
            component.append(n)
            for edge in incident.get(n, ()):
                for m in edge:
                    if m in pending:
                        stack.append(m)
                        pending.remove(m)
        component.sort()
        arms = sorted({edge for n in component for edge in incident.get(n, ())})
        best = None
        # Only shared vertices in the same envelope neighbourhood can couple
        # these choices; all nonincident road edges keep their original IDs.
        for indices in product(*(range(len(movable[n])) for n in component)):
            for n, i in zip(component, indices):
                xy[n], choices[n] = movable[n][i]
            disconnected, metres = 0, 0.
            used_mouths = {}
            for n in component:
                for j, opening in choices[n].items():
                    if len(opening[3]) >= 2 and opening[5].role != "entrance":
                        used_mouths.setdefault((j, id(opening)), set())
            for a, b in arms:
                old, current, near, crossed = crossing(a, b)
                if not crossed:
                    metres += current.length
                    continue
                route, _ = best_route(a, b, old, near, crossed)
                if route is None:
                    disconnected += 1
                else:
                    metres += route[0]
                    for n in (a, b):
                        for j, opening in choices.get(n, {}).items():
                            seen = used_mouths.get((j, id(opening)))
                            if seen is not None and j in crossed:
                                track = LineString(tuple(project(*p)) for p in route[2])
                                seen.update(i for i, mouth in enumerate(opening[3])
                                            if track.distance(mouth) <= WIRE_ALLOWANCE_M)
            if any(len(mouths) < 2 for mouths in used_mouths.values()):
                # Do not keep the first half of a failed through passage:
                # both mouths must connect out to the supported road arms.
                continue
            score = (disconnected, metres, indices)
            if best is None or score < best:
                best = score
        for n, i in zip(component, best[2]):
            xy[n], choices[n] = movable[n][i]

    nodes = [node_coord(n) for n in range(len(original))]
    for index, (edge, trace) in enumerate(zip(outdoor['edges'], outdoor['shapes'], strict=True)):
        a, b, _, *metadata = edge
        if len(trace) != 2 or any(list(p) != list(outdoor['nodes'][n]) for p, n in zip(trace, (a, b))):
            raise ValueError('structure reconciliation must receive Wayfind’s noded two-point outdoor edges')
        old, current, near, crossed = crossing(a, b)
        if not crossed:
            edges.append(edge)
            shapes.append(trace)
            continue
        chosen, rejected_support = best_route(a, b, old, near, crossed)
        if chosen is None:
            blocked = {'edge': index, 'structures': [sites[j].id for j in crossed]}
            if rejected_support:
                blocked['reason'] = 'no_continuously_supported_passage'
            audit['blocked'].append(blocked)
            # Retain the attached side of the road as a dead-end up to the
            # clearance boundary. A junction already inside a certified
            # aperture can approach that aperture's solid rim, not cross it.
            pinned = {j: {choices[n][j][0]: choices[n][j] for n in (a, b) if j in choices.get(n, {})}
                      for j in near}
            retain_tails(a, b, current, unary_union([
                next(iter(pinned[j].values()))[4] if len(pinned[j]) == 1 else sites[j].blocked
                for j in near
            ]), metadata)
            continue
        length_m, ids, geo = chosen
        length = round(length_m, 3)
        edges.append([a, b, length, *metadata])
        shapes.append(geo)
        audit['diverted'].append({'edge': index, 'structures': [sites[j].id for j in crossed],
                                 'openings': list(ids), 'metres': length})

    active = {n for a, b, *_ in edges for n in (a, b)}
    # An old endpoint inside a wall can only fall back along one of its
    # original approach arms, not to an arbitrary nearby node across the wall.
    def rebound(n):
        if n in active:
            return n
        candidates = sorted(tail_for.get(n, ()) & active) if n in tail_for else []
        if len(candidates) == 1:
            return candidates[0]
        return n  # disconnected; the caller's reachability audit reports it

    targets = {key: sorted({rebound(n) for n in ids}) for key, ids in outdoor['targets'].items()}
    entrances = {key: rebound(n) for key, n in outdoor['entrances'].items()}
    for key, old in outdoor['entrances'].items():
        if (new := entrances[key]) != old:
            audit['target_approaches'].append({
                'entrance': key, 'old_node': old, 'approach_node': new,
                'offset_m': round(Point(original[old]).distance(Point(xy[new])), 3),
            })
    stats = dict(outdoor['stats'], nodes=len(nodes), edges=len(edges),
                 connector_edges=sum(bool(e[3] & 8) for e in edges))
    return dict(outdoor, nodes=nodes, edges=edges, shapes=shapes, targets=targets,
                entrances=entrances, stats=stats), audit


def load_structures(path, features, project):
    """Read the declared openings, using referenced model geometry as envelope."""
    footprints = {}
    selected = set()
    for feature in features:
        props = feature["properties"]
        fid = props["id"]
        if fid in footprints:
            raise ValueError(f"duplicate model footprint {fid}")
        footprints[fid] = feature["geometry"]
        if "routing_footprint" in props and type(props["routing_footprint"]) is not bool:
            raise ValueError(f"{fid}: routing_footprint must be a boolean")
        if props.get("routing_footprint"):
            selected.add(fid)
    apertures = {}
    if path.is_file():
        raw = json.loads(path.read_bytes())
        if raw.get("type") != "FeatureCollection" or not isinstance(raw.get("features"), list):
            raise ValueError(f"{path.name}: expected a GeoJSON FeatureCollection")
        used = set()
        for feature in raw["features"]:
            props = feature.get("properties") or {}
            identity, owner = props.get("id"), props.get("footprint")
            role, grade = props.get("role"), props.get("ground")
            if (feature.get("type") != "Feature" or not isinstance(identity, str) or not identity
                    or identity in used or not isinstance(owner, str) or owner not in footprints
                    or role not in ("through", "entrance") or not isinstance(grade, dict)
                    or set(grade) != {"min_m", "max_m"}
                    or any(type(z) not in (int, float) or not isfinite(z) for z in grade.values())
                    or grade["min_m"] > grade["max_m"]):
                raise ValueError(f"{path.name}: malformed or duplicated aperture {identity!r}")
            geometry = shape(feature["geometry"])
            if geometry.geom_type != "Polygon" or not geometry.is_valid or geometry.is_empty or geometry.has_z:
                raise ValueError(f"{identity}: expected a valid horizontal opening Polygon")
            used.add(identity)
            selected.add(owner)
            apertures.setdefault(owner, []).append(Opening(
                identity, transform(project, geometry), grade["min_m"], grade["max_m"], role))
    return [Structure(fid, transform(project, shape(footprints[fid])), tuple(apertures.get(fid, ())))
            for fid in sorted(selected)]

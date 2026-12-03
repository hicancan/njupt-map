"""One building from its grammar: unique geometry (walls, roof, bands) plus placed components."""
from __future__ import annotations
from dataclasses import dataclass, field
import hashlib
import math

from shapely import affinity
from shapely.geometry import Point, Polygon, box as footprint_box
from shapely.ops import unary_union

from .facade_runs import paths
from .landmarks import colonnade
from .mesh import Part, box, flat, rings, walls
from .room_windows import aperture_rooms

FACINGS = (('N', 0.), ('E', 90.), ('S', 180.), ('W', 270.))
CAP_M = .6          # forms thinner than this are caps on the mass below, drawn by the grammar's bands
QUANT = .05


@dataclass
class Placement:
    component: str
    params: dict
    x: float
    y: float
    z: float
    yaw: float                   # radians about +z; local +y turns to (-sin yaw, cos yaw)
    room: str | None = None
    observation_part: str | None = None
    pane_rooms: tuple[str | None, ...] | None = None


@dataclass
class Built:
    id: str
    unique: dict = field(default_factory=dict)          # material -> Part, campus metres
    placements: list = field(default_factory=list)
    coarse: dict = field(default_factory=dict)          # material -> Part

    # Optional segmentation label. The ordinary scene always leaves this empty.
    observation_part: str | None = None

    def part(self, material, coarse=False):
        if self.observation_part:
            material = f'{material}@{self.observation_part}'
        bucket = self.coarse if coarse else self.unique
        return bucket.setdefault(material, Part(material))


def quantize(params: dict) -> dict:
    return {k: (round(v / QUANT) * QUANT if isinstance(v, float) else v) for k, v in sorted(params.items())}


def floor_selector(selector: str, level: int, levels: int) -> bool:
    if selector == 'all':
        return True
    if selector == 'top':
        return level == levels
    if '-' in selector:
        a, b = selector.split('-')
        return int(a) <= level <= (int(b) if b else levels)
    return level == int(selector)


def facing(nx, ny):
    bearing = math.degrees(math.atan2(nx, ny)) % 360
    return min(FACINGS, key=lambda f: min(abs(bearing - f[1]), 360 - abs(bearing - f[1])))[0]


def storeys(grammar, levels, top):
    """Floor base heights, from the ground up; the floors share what the ground floor leaves."""
    if 'levels_m' in grammar.get('storeys', {}):
        heights = grammar['storeys']['levels_m']
    else:
        ground = grammar.get('storeys', {}).get('ground_m', top / levels)
        rest = (top - ground) / max(1, levels - 1)
        heights = [ground] + [rest] * (levels - 1)
    bases, z = [], 0.
    for h in heights:
        bases.append((z, h)); z += h
    return bases


def seeded(text: str) -> float:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def build(grammar: dict, record: dict, masses: list, entrances: dict, rooms: list, vocabulary: dict,
          form_ids: dict | None = None, observation_parts: dict | None = None, *, window_rooms=None) -> Built:
    """record: the map's building properties; masses: [(Polygon, base, top)] from building_forms in campus metres."""
    if 'residence' in grammar:
        from .residence import build as build_residence
        return build_residence(grammar, record, masses)
    out = Built(grammar['id'])
    signs = vocabulary.get('glyphs', {})
    if gym := grammar.get('gym'):
        from .sports_halls import new_hall, old_hall
        if gym['kind']=='paired-halls': new_hall(out,gym,masses,form_ids or {})
        elif gym['kind']=='hall-and-annex': old_hall(out,gym,masses,signs)
        else: raise ValueError(f"unknown sports hall profile {gym['kind']}")
        return out
    wall = grammar.get('wall', 'tile-white')
    def finish_for(base, height):
        return next((spec for spec in grammar.get('mass_finishes', ())
                     if all(abs(u-v) < .005 for u, v in
                            zip(spec['interval_m'], (base, height), strict=True))), None)

    # An explicitly finished suspended slab is a volume at its actual level,
    # even if thinner than the generic decorative-cap cutoff.
    solids = [(g, b, t) for g, b, t in masses if t - b >= CAP_M or finish_for(b, t)]
    if step := grammar.get('stepped_hall'):
        from .public_halls import stepped_hall
        solids = stepped_hall(solids, step)
    if front := grammar.get('terraced_atrium'):
        from .atrium import mapped_shells, assemble
        solids = mapped_shells(front, form_ids or {})
        assemble(out, front, form_ids or {}, rooms, wall, signs)
    top = max(t for _, _, t in solids)
    levels = int(record.get('levels', 1))
    floors = storeys(grammar, levels, top)
    plinth = grammar.get('plinth')
    roof = grammar.get('roof', {})
    parapet = roof.get('parapet_m', 0.)

    for polygon, base, height in solids:
        if observation_parts is not None:
            out.observation_part = observation_parts.get((polygon, base, height))
        first_placement = len(out.placements)
        # A stone deck or suspended slab has its own exposed top/soffit.
        # Reserve these volumes for plain finishes, without facade-band or
        # parapet repeats on the interior of a load-bearing platform.
        finish = finish_for(base, height)
        if finish:
            for coarse in (False, True):
                face = out.part(finish['wall'], coarse)
                walls(face, polygon, base, height)
                flat(out.part(finish['top'], coarse), polygon, height)
                if base > 0:
                    flat(face, polygon, base, up=False)
            continue
        # coarse stand-in: the same mass, plain
        walls(out.part(wall, True), polygon, base, height); flat(out.part(roof.get('material', 'roof-membrane'), True), polygon, height)
        walls(out.part(wall), polygon, base, height + parapet)
        roof_part = out.part(roof.get('material', 'roof-membrane'))
        flat(roof_part, polygon, height)
        if base > .01 and grammar.get('map_clearance'):
            flat(out.part(wall), polygon, base, up=False)
        if parapet and 'parapet_cap' in roof:
            fit_parapet_cap(out, polygon, height, parapet, wall, roof['parapet_cap'])
        elif parapet:
            inner = polygon.buffer(-.25, join_style=2)
            if not inner.is_empty and inner.geom_type == 'Polygon':
                walls(out.part(wall), Polygon(inner.exterior.coords), height, height + parapet, occlude_foot=False, inward=True)
                flat(out.part('paint-grey'), polygon.difference(inner), height + parapet)
        if plinth and base <= .01:
            band_around(out, polygon, 0., plinth['height_m'], .03, plinth['material'])
        for b in grammar.get('bands', []):
            material = b.get('material', vocabulary['components'][b['c']]['materials']['body'])
            spec = {**vocabulary['components'][b['c']]['defaults'], **{k: v for k, v in b.items() if k.endswith('_m')}}
            if b.get('at') == 'top':
                band_around(out, polygon, height + parapet - spec['h_m'], height + parapet, spec['depth_m'], material)
            elif 'floors' in b:
                for level, (z, _) in enumerate(floors, 1):
                    if base < z < height - 1 and floor_selector(b['floors'], level, levels):
                        band_around(out, polygon, z - spec['h_m'] / 2, z + spec['h_m'] / 2, spec['depth_m'], material)
        facades(out, grammar, polygon, base, height, floors, levels, wall, rooms, vocabulary, window_rooms)
        if height >= top - .01:
            roof_equipment(out, grammar, polygon, height)
        if out.observation_part:
            for pl in out.placements[first_placement:]:
                pl.observation_part = out.observation_part

    out.observation_part = None
    if grammar.get('public_hall_details'):
        from .public_halls import features
        features(out, grammar, form_ids or {}, signs)

    if academic := grammar.get('academic_detail'):
        from .academic import detail
        if len(solids) != 1:
            raise ValueError(f'{out.id}: facade details require one mapped mass')
        polygon, _, height = solids[0]
        detail(out, polygon, height, academic, signs)
    anchored_roof_equipment(out, grammar, solids, vocabulary)

    for feature in grammar.get('features', []):
        out.observation_part = feature.get('observation_part') if observation_parts is not None else None
        if feature.get('kind') == 'roof-screen':
            for g, _, t in solids:
                if abs(t-top) < .02:
                    band_around(out, g, t-feature['h_m'], t+parapet, .10, feature['material'])
            continue
        if feature.get('kind') == 'colonnade':
            colonnade(out, feature, solids, signs)
            continue
        at = entrances.get(feature.get('entrance'))
        if at is None:
            continue
        polygon = max((g for g, _, _ in solids), key=lambda g: -g.exterior.distance(at))
        x, y, yaw = on_edge(polygon, at)
        params = {k: v for k, v in feature.items() if k not in ('c', 'entrance', 'observation_part')}
        out.placements.append(Placement(feature['c'], params, x, y, 0., yaw, observation_part=out.observation_part))
    out.observation_part = None
    return out


def fit_parapet_cap(out, polygon, height, parapet, wall, cap):
    """Follow both the roof edge and its inner courtyard edges without filling the roofs."""
    thickness, lip = cap['height_m'], cap['lip_m']
    if not .02 <= thickness <= .5 or not 0. <= lip <= .18:
        raise ValueError(f'{out.id}: parapet cap thickness/lip out of range')
    inner = polygon.buffer(-.25, join_style=2)
    for face in getattr(inner, 'geoms', [inner]):
        if not face.is_empty:
            walls(out.part(wall), face, height, height + parapet, occlude_foot=False, inward=True)
    cap_plan = polygon.buffer(lip, join_style=2).difference(polygon.buffer(-(.25 + lip), join_style=2))
    part = out.part(cap['material'])
    z = height + parapet
    for lip_strip in getattr(cap_plan, 'geoms', [cap_plan]):
        if lip_strip.geom_type == 'Polygon' and not lip_strip.is_empty:
            walls(part, lip_strip, z, z + thickness, occlude_foot=False)
            flat(part, lip_strip, z, up=False)
            flat(part, lip_strip, z + thickness)


def band_around(out: Built, polygon: Polygon, z0, z1, depth, material):
    grown = polygon.buffer(depth, join_style=2)
    if grown.geom_type != 'Polygon':
        return
    part = out.part(material)
    walls(part, Polygon(grown.exterior.coords), z0, z1, occlude_foot=False)
    lip = Polygon(grown.exterior.coords).difference(Polygon(polygon.exterior.coords))
    for piece in getattr(lip, 'geoms', [lip]):
        if piece.geom_type == 'Polygon' and not piece.is_empty:
            flat(part, piece, z1)
            flat(part, piece, z0, up=False)


def facades(out: Built, grammar, polygon, base, height, floors, levels, wall, rooms,
            vocabulary=None, window_rooms=None):
    rules = grammar.get('facades', [])
    regions = []
    academic = grammar.get('academic_detail', {})
    if panel_specs := academic.get('panels', []) + academic.get('blank_bays', []):
        from .academic import panel_regions, panel_replaces_bay
        regions = panel_regions(polygon, panel_specs)
    for ring_kind, ring in rings(polygon):
        for run in paths(ring, grammar.get('facade_chord_m', 0.)):
            length = run.length
            if length < 1:
                continue
            _, _, nx, ny, _ = run.face(length/2, min(1., length))
            side = facing(nx, ny)
            rule = next((r for r in rules if matches(r['where'], ring_kind, side, length)), None)
            if rule is None:
                continue
            usable = length - 2 * rule.get('margin_m', 0.)
            if usable < rule['bay_m'] * .6:
                continue
            n = max(1, round(usable / rule['bay_m'])); bay = usable / n
            yaw = math.atan2(-nx, ny)
            rhythm = rule.get('rhythm', 'A')
            for i in range(n):
                t = rule.get('margin_m', 0.) + (i + .5) * bay
                cx, cy, nx, ny, yaw = run.face(t, bay * .96)
                letter = rhythm[i % len(rhythm)]
                for level, (z, h) in enumerate(floors, 1):
                    if z < base - .01 or z + h > height + .01:
                        continue
                    for selector, bays in rule['floors'].items():
                        if not floor_selector(selector, level, levels):
                            continue
                        for c in bays.get(letter, []):
                            params = {k: v for k, v in c.items() if k not in ('c', 'sill_m')}
                            if params.get('w_m') == 'bay':
                                params['w_m'] = bay
                            if params.get('h_m') == 'storey':
                                params['h_m'] = h
                            for dim in ('w_m', 'h_m'):
                                v = params.get(dim)
                                if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))
                                                      or not math.isfinite(v) or v <= 0):
                                    raise ValueError(f"{grammar['id']}: invalid facade {dim}={v!r}")
                            if regions and panel_replaces_bay(regions,cx,cy,z+c.get('sill_m',0.),
                                                            params.get('w_m',0.),params.get('h_m',0.)):
                                continue
                            room, panes = None, None
                            if window_rooms is not None:
                                room, panes = aperture_rooms(window_rooms, grammar['id'], level, cx, cy, nx, ny,
                                                             c['c'], params, vocabulary, quantize)
                            else:
                                room = room_at(rooms, grammar['id'], level, cx - nx * 1.5, cy - ny * 1.5)
                            out.placements.append(Placement(c['c'], params, cx, cy, z + c.get('sill_m', 0.), yaw,
                                                            room, pane_rooms=panes))
                        break
            if 'piers' in rule:
                spec = rule['piers']
                for i in range(n if run.closed else n + 1):
                    t = rule.get('margin_m', 0.) + i * bay
                    params = {k: v for k, v in spec.items() if k != 'c'}
                    params['h_m'] = round(height - base, 2)
                    px, py, _, _, pyaw = run.face(t, min(bay, .8))
                    out.placements.append(Placement(spec['c'], params, px, py, base, pyaw))


def matches(where, ring_kind, side, length):
    return (where.get('ring', ring_kind) == ring_kind and side in where.get('facing', [side])
            and length >= where.get('min_length_m', 0))


def room_at(rooms, building, level, x, y):
    floor = f'{building}/{level}'
    for room_id, parent, polygon in rooms:
        if parent == floor and polygon.contains(Point(x, y)):
            return room_id
    return None


def on_edge(polygon: Polygon, point: Point):
    """The nearest wall to a point: where on it, and the yaw that faces out of the building."""
    best = None
    for _, ring in rings(polygon):
        for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
            length = math.hypot(x1 - x0, y1 - y0)
            if length < 1e-6:
                continue
            dx, dy = (x1 - x0) / length, (y1 - y0) / length
            t = max(0, min(length, (point.x - x0) * dx + (point.y - y0) * dy))
            px, py = x0 + dx * t, y0 + dy * t
            d = math.hypot(point.x - px, point.y - py)
            if best is None or d < best[0]:
                best = (d, px, py, math.atan2(-dy, -dx))
    _, x, y, yaw = best
    return x, y, yaw


def roof_equipment(out: Built, grammar, polygon: Polygon, height):
    inset = polygon.buffer(-3, join_style=2)
    if inset.is_empty:
        return
    if inset.geom_type != 'Polygon':
        inset = max(inset.geoms, key=lambda g: g.area)
    minx, miny, maxx, maxy = inset.bounds
    taken = []
    for k, item in enumerate(grammar.get('roof', {}).get('equipment', [])):
        if 'offset_m' in item:
            continue
        params = {k2: v for k2, v in item.items() if k2 not in ('c', 'count')}
        for i in range(int(item.get('count', 1))):
            for attempt in range(40):
                key = f"{grammar['id']}/{k}/{i}/{attempt}"
                x = minx + (maxx - minx) * seeded(key + 'x'); y = miny + (maxy - miny) * seeded(key + 'y')
                p = Point(x, y)
                if inset.contains(p) and all(p.distance(q) > 4 for q in taken):
                    taken.append(p)
                    out.placements.append(Placement(item['c'], params, x, y, height, 0.))
                    break

def anchored_roof_equipment(out, grammar, solids, vocabulary):
    """Place a single measured assembly on the exposed roof that supports its entire footprint."""
    items = [i for i in grammar.get('roof', {}).get('equipment', []) if 'offset_m' in i]
    if not items:
        return
    centre = unary_union([g for g, _, _ in solids]).centroid
    for item in items:
        if item.get('count', 1) != 1:
            raise ValueError(f"{out.id}: explicit roof placement takes one assembly")
        dx, dy = item['offset_m']
        x, y = centre.x + dx, centre.y + dy
        yaw = math.radians(item.get('yaw_deg', 0.))
        params = {k: v for k, v in item.items() if k not in ('c', 'count', 'offset_m', 'yaw_deg')}
        spec = {**vocabulary['components'][item['c']]['defaults'], **params}
        w, d = spec['w_m'], spec['d_m']
        foot = footprint_box(-w/2, -d/2, w/2, d/2)
        foot = affinity.translate(affinity.rotate(foot, yaw, origin=(0, 0), use_radians=True), x, y)
        roofs = sorted(solids, key=lambda a: -a[2])
        for polygon, _, height in roofs:
            if not polygon.covers(foot):
                continue
            if any(other.intersection(foot).area > 1e-6 for other, _, t in roofs if t > height+.01):
                continue
            out.placements.append(Placement(item['c'], params, x, y, height, yaw))
            break
        else:
            raise ValueError(f"{out.id}: {item['c']} footprint at {item['offset_m']} is outside an exposed roof")

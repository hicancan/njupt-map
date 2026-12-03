"""Select adjacent modeled apertures using same-floor interior evidence, not nearest room."""
from __future__ import annotations

from collections import defaultdict
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

# metres: allowance between shell and registered floor plan, then through
# the exterior wall thickness / registration gap, never across circulation.
_MAX_SHELL_GAP = 2.7
_MAX_INSET = 1.24
_MIN_INTERIOR = .23
_EPS = .06
_RAY = _MAX_SHELL_GAP + _MAX_INSET + _MIN_INTERIOR + _EPS


def spans(ray, area, depth=_EPS):
    hit = ray.intersection(area)
    pieces = getattr(hit, 'geoms', [hit])
    for p in pieces:
        if p.geom_type != 'LineString' or p.length < depth:
            continue
        if not area.contains(p.interpolate(.5, normalized=True)):
            continue
        a, b = (ray.project(Point(c)) for c in (p.coords[0], p.coords[-1]))
        yield min(a, b), max(a, b)


class FloorApertures:
    """A surveyed (or separately authored) plan and its room/core obstacles."""
    def __init__(self, plate, rooms, cores):
        self.plate = plate
        self.ids = [r[0] for r in rooms] + [None for _ in cores]
        self.solid = [r[1] for r in rooms] + list(cores)
        self.index = STRtree(self.solid)

    def first(self, x, y, nx, ny):
        ray = LineString(((x, y), (x - nx*_RAY, y - ny*_RAY)))
        bearing = min(spans(ray, self.plate), default=None)
        if bearing is None:
            return None
        front, back = bearing
        if front > _MAX_SHELL_GAP or back - front < _MIN_INTERIOR:
            return None
        hits = []
        for i in self.index.query(ray, predicate='intersects'):
            for lo, hi in spans(ray, self.solid[i]):
                # Stay on the first continuous piece of the floor plate:
                # the opposite side of a courtyard cannot own this window.
                lo, hi = max(lo, front), min(hi, back)
                if hi - lo >= _EPS and lo - front <= _MAX_INSET:
                    hits.append((lo, hi, self.ids[i]))
        if not hits:
            return None
        hits.sort(key=lambda x: (x[0], x[1], x[2] or ''))
        hit, hi, rid = hits[0]
        # A core, hairline or two plausible front rooms is not a binding.
        if rid is None or hi - hit < _MIN_INTERIOR:
            return None
        if any(other != rid and lo < hit + _EPS for lo, _, other in hits[1:]):
            return None
        return rid

    def room(self, x, y, nx, ny, aperture_m):
        centre = self.first(x, y, nx, ny)
        if centre is None:
            return None
        dx, dy = ny*aperture_m*.24, -nx*aperture_m*.24
        others = [self.first(x+sign*dx, y+sign*dy, nx, ny) for sign in (-1, 1)]
        return centre if centre in others and all(r in (None, centre) for r in others) else None


class WindowRooms:
    def __init__(self, rooms, plates, cores):
        by_floor = defaultdict(list)
        for rid, floor, polygon in rooms:
            by_floor[floor].append((rid, polygon))
        self.floors = {fid: FloorApertures(plate, by_floor[fid], cores.get(fid, ()))
                       for fid, plate in plates.items() if by_floor[fid]}

    def room(self, building, level, x, y, nx, ny, width):
        f = self.floors.get(f'{building}/{level}')
        return f.room(x, y, nx, ny, width) if f is not None else None


def aperture_width(component, params, vocabulary):
    """Only window glass carrying the renderer's room emission, not decorations."""
    spec = vocabulary['components'][component]
    if spec['generator'] not in ('window', 'curtain_wall'):
        return None
    if not any(vocabulary['materials'].get(mat, {}).get('emission') == 'room'
               for mat in spec['materials'].values()):
        return None
    return params.get('w_m', spec['defaults']['w_m'])

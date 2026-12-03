"""College-campus gateway exteriors; the map still owns places and circulation."""
from __future__ import annotations

import math
from itertools import pairwise

from shapely.geometry import LineString, shape

from .mesh import Part, box


def pavilion(p):
    """Mirrored high end walls flank low screened pavilions, with open roof slats."""
    shell, rim, glazing = (Part(k) for k in ('wall', 'rim', 'glazing'))
    w, d, h, spacing = (p[k] for k in ('width_m', 'depth_m', 'height_m', 'pair_spacing_m'))
    if not (w > 2 and d > 2 and h > 2 and spacing > w):
        raise ValueError('invalid gateway exterior dimensions')
    for sign in (-1, 1):
        # u increases away from the avenue: never put both high ends on one side.
        def block(mat, left, right, back, front, toe, top):
            a, b = sorted((sign * (spacing/2 + left*w), sign * (spacing/2 + right*w)))
            box(mat, a, back*d, toe*h, b, front*d, top*h, bottom=toe > 0)

        block(shell, -.52, .49, -.50, .50, 0, .035)
        block(shell, -.43, .42, -.40, .40, .035, .75)
        # A dark recessed roof, not a solid cyan lid. The tall terminal's
        # separately raised coping leaves the visible depression open at top.
        for lo, hi in ((.10, .14), (.44, .48)):
            block(shell, lo, hi, -.42, .42, .74, 1.045)
        for back, front in ((-.42, -.38), (.38, .42)):
            block(shell, .10, .48, back, front, .74, 1.045)
        block(shell, .10, .48, -.40, .40, .035, .975)
        block(glazing, .14, .44, -.38, .38, .976, .99)

        for y in (-.409, .402):
            block(glazing, -.40, .09, y, y+.006, .18, .735)
            for i in (1, 2, 3):
                xx = -.40+i*.49/4
                block(rim, xx-.009, xx+.009, y-.005, y+.013, .18, .735)
            block(rim, -.40, .09, y-.005, y+.013, .37, .39)
        # Turquoise fascia returns down the inner corners, on both elevations.
        for y in (-.45, .40):
            block(rim, -.48, -.40, y, y+.045, .04, .87)
            block(rim, -.48, .10, y, y+.045, .77, .87)
        for xx in (-.48, .055):
            block(rim, xx, xx+.045, -.45, .445, .77, .87)
        for j in range(1, 8):
            yy = -.405 + j*.81/8
            block(shell, -.445, .075, yy-.011, yy+.011, .825, .855)
    return {'wall': shell, 'rim': rim, 'glazing': glazing}


def layout(layers, local, entries):
    """Take the cross-street axis from one named local way, not the POI offset."""
    from .building import Placement
    places = {f['properties']['id']: f for f in layers['places']}
    ways = {f['properties']['id']: f for f in layers['ways']}
    seen = set()
    result = []
    for entry in entries:
        name = entry['place']
        if name in seen or name not in places:
            raise ValueError(f'unknown or repeated mapped gateway {name!r}')
        seen.add(name)
        point = local(shape(places[name]['geometry']))
        route = local(shape(ways[entry['approach_way']]['geometry']))
        if point.geom_type != 'Point' or route.geom_type != 'LineString':
            raise ValueError(f'{name}: expected mapped point and approach line')
        segments = [LineString([a,b]) for a,b in pairwise(route.coords) if math.dist(a,b) > .1]
        if not segments:
            raise ValueError(f'{name}: empty approach')
        edge = min(segments, key=point.distance)
        if edge.distance(point) > 25:
            raise ValueError(f'{name}: landmark misses its approach')
        mid = edge.interpolate(edge.project(point))
        (x0,y0),(x1,y1) = edge.coords
        yaw = (math.atan2(y1-y0, x1-x0) - math.pi/2) % math.pi
        params = entry['params']
        if 'post_spacing_m' not in entry:
            result.append(Placement(entry['model'], params, mid.x, mid.y, .04, yaw))
            continue
        # The unsurveyed end gates use plain freestanding neutral posts only.
        gap = entry['post_spacing_m']
        if gap <= params['w_m'] + 4:
            raise ValueError(f'{name}: posts block the approach')
        for sign in (-1, 1):
            dx, dy = sign*gap/2*math.cos(yaw), sign*gap/2*math.sin(yaw)
            # pier's origin is on its back face; centre its thickness at the station.
            offset = params['depth_m']/2
            result.append(Placement(entry['model'], params, mid.x+dx+offset*math.sin(yaw),
                                    mid.y+dy-offset*math.cos(yaw), .04, yaw))
    return result

"""Geometry in metres: a Part is one material's triangles, flat-shaded, with object-space pattern coordinates."""
from __future__ import annotations
from dataclasses import dataclass, field
import math

import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient


@dataclass
class Part:
    material: str
    positions: list = field(default_factory=list)   # [(x, y, z)] three per triangle
    uvs: list = field(default_factory=list)          # [(u, v)] metres
    ao: list = field(default_factory=list)           # [0..1] per vertex

    def tri(self, a, b, c, ua, ub, uc, occlusion=(1., 1., 1.)):
        self.positions += [a, b, c]; self.uvs += [ua, ub, uc]; self.ao += list(occlusion)

    def quad(self, a, b, c, d, ua, ub, uc, ud, occlusion=(1., 1., 1., 1.)):
        """a b c d counter-clockwise seen from the side the face looks to."""
        self.tri(a, b, c, ua, ub, uc, occlusion[:3]); self.tri(a, c, d, ua, uc, ud, (occlusion[0], occlusion[2], occlusion[3]))

    def arrays(self):
        p = np.asarray(self.positions, dtype=np.float64).reshape(-1, 3)
        n = np.cross(p[1::3] - p[0::3], p[2::3] - p[0::3])
        length = np.linalg.norm(n, axis=1, keepdims=True); length[length == 0] = 1
        n = np.repeat(n / length, 3, axis=0)
        return p, n, np.asarray(self.uvs, dtype=np.float64).reshape(-1, 2), np.asarray(self.ao, dtype=np.float64)

    def __len__(self):
        return len(self.positions) // 3


def box(part: Part, x0, y0, z0, x1, y1, z1, bottom=False):
    """An axis-aligned box; the bottom face only when asked, since most boxes sit on something."""
    v = lambda x, y, z: (x, y, z)
    # +y, -y, +x, -x faces, top, optional bottom
    part.quad(v(x1, y1, z0), v(x0, y1, z0), v(x0, y1, z1), v(x1, y1, z1), (x1, z0), (x0, z0), (x0, z1), (x1, z1))
    part.quad(v(x0, y0, z0), v(x1, y0, z0), v(x1, y0, z1), v(x0, y0, z1), (x0, z0), (x1, z0), (x1, z1), (x0, z1))
    part.quad(v(x1, y0, z0), v(x1, y1, z0), v(x1, y1, z1), v(x1, y0, z1), (y0, z0), (y1, z0), (y1, z1), (y0, z1))
    part.quad(v(x0, y1, z0), v(x0, y0, z0), v(x0, y0, z1), v(x0, y1, z1), (y1, z0), (y0, z0), (y0, z1), (y1, z1))
    part.quad(v(x0, y0, z1), v(x1, y0, z1), v(x1, y1, z1), v(x0, y1, z1), (x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if bottom:
        part.quad(v(x0, y1, z0), v(x1, y1, z0), v(x1, y0, z0), v(x0, y0, z0), (x0, y1), (x1, y1), (x1, y0), (x0, y0))


def cylinder(part: Part, cx, cy, r, z0, z1, sides=12, cap=True):
    for i in range(sides):
        a0, a1 = 2 * math.pi * i / sides, 2 * math.pi * (i + 1) / sides
        p0 = (cx + r * math.cos(a0), cy + r * math.sin(a0)); p1 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        u0, u1 = r * a0, r * a1
        part.quad((*p0, z0), (*p1, z0), (*p1, z1), (*p0, z1), (u0, z0), (u1, z0), (u1, z1), (u0, z1))
        if cap: part.tri((cx, cy, z1), (*p0, z1), (*p1, z1), (cx, cy), p0, p1)


def flat(part: Part, polygon: Polygon, z, up=True):
    """A horizontal polygon with holes, triangulated along its own edges."""
    for t in constrained_delaunay_triangles(polygon).geoms:
        a, b, c = list(t.exterior.coords)[:3]
        if not polygon.contains(t.representative_point()):
            continue
        ccw = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0
        if ccw != up:
            b, c = c, b
        part.tri((*a, z), (*b, z), (*c, z), a, b, c)


def rings(polygon: Polygon):
    """Exterior counter-clockwise, holes clockwise: every edge's outward normal is (dy, -dx)."""
    polygon = orient(polygon, 1.0)
    yield 'outer', list(polygon.exterior.coords)
    for hole in polygon.interiors:
        yield 'inner', list(hole.coords)


def extrude(part, profile, half_depth):
    """Extrude a local X/Z outline about Y=0; holes stay open."""
    for poly in getattr(profile, 'geoms', (profile,)):
        if poly.geom_type != 'Polygon' or poly.is_empty:
            continue
        for tri in constrained_delaunay_triangles(poly).geoms:
            a, b, c = list(orient(tri).exterior.coords)[:3]
            for u, v, w, y in ((a, b, c, -half_depth), (a, c, b, half_depth)):
                part.tri((u[0], y, u[1]), (v[0], y, v[1]), (w[0], y, w[1]), u, v, w)
        for _, loop in rings(poly):
            for a, b in zip(loop, loop[1:]):
                part.quad((a[0], -half_depth, a[1]), (a[0], half_depth, a[1]),
                          (b[0], half_depth, b[1]), (b[0], -half_depth, b[1]), a, a, b, b)


def walls(part: Part, polygon: Polygon, z0, z1, occlude_foot=True, inward=False):
    """Vertical faces around every ring, facing out of the solid (or into it); the foot darkened at the ground."""
    for kind, ring in rings(polygon):
        # An inner ring sees less open sky, especially at its foot. A long narrow
        # courtyard has a smaller effective width (4 area / perimeter) than a plaza.
        if kind == 'inner':
            court = Polygon(ring)
            width = 4. * court.area / max(court.length, 1e-6)
            openness = width / max(width + 2. * (z1 - z0), 1e-6)
            court_foot = .56 + .44 * openness
        else:
            court_foot = 1.
        along = 0.
        for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
            length = math.hypot(x1 - x0, y1 - y0)
            if length < 1e-6:
                continue
            foot = (.55 if occlude_foot and z0 <= .01 else 1.) * court_foot
            if inward:
                part.quad((x1, y1, z0), (x0, y0, z0), (x0, y0, z1), (x1, y1, z1),
                          (along + length, z0), (along, z0), (along, z1), (along + length, z1), (foot, foot, 1., 1.))
            else:
                part.quad((x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1),
                          (along, z0), (along + length, z0), (along + length, z1), (along, z1), (foot, foot, 1., 1.))
            along += length

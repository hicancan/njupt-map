"""Deterministic facade triangles with metre-based material coordinates."""
from math import hypot

from context import triangulate


def patch(actor, mat, coords, uv, reverse=False):
    tris = ((0, 1, 2), (0, 2, 3)) if len(coords) == 4 else ((0, 1, 2),)
    actor.setdefault(mat, [[], []])
    for tri in tris:
        for i in tri[::-1] if reverse else tri:
            actor[mat][0].append(tuple(round(c, 6) for c in coords[i]))
            actor[mat][1].append(uv[i])


def wall(actor, mat, a, b, bottom, top, s=0):
    span = hypot(b[0]-a[0], b[1]-a[1])
    if span < .000001 or top - bottom < .000001:
        return
    patch(actor, mat, [(*a, bottom), (*b, bottom), (*b, top), (*a, top)],
          [(s, bottom), (s+span, bottom), (s+span, top), (s, top)])


def lid(actor, mat, poly, z, reverse=False):
    for tri in triangulate(poly):
        patch(actor, mat, [(*p, z) for p in tri], tri, reverse)

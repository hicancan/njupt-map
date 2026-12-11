"""Project shared glazed component meshes onto exposed Luanti wall faces.

The compiler provides every opening and pane outline. The adapter deals only
with renderer resolution: its target is the nearest exposed one-metre cell
face, not a new campus layout or a second source of window dimensions.
"""
from collections import defaultdict
from dataclasses import dataclass
import math

import numpy as np
from shapely.affinity import affine_transform, translate
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from twinview_compile.components import GENERATORS
from twinview_compile.mesh import Part, flat


# A one-metre cell can shift a face midpoint at most half a cell diagonal.
FACE_REACH = math.sqrt(.5) + .005
EPS = 1e-5


@dataclass
class Opening:
    at: np.ndarray
    along: np.ndarray
    out: np.ndarray
    reach: float
    floor: tuple
    roles: dict


def projected_parts(spec, params):
    """Union the literal front projections of the shared window triangles."""
    roles = {}
    for role, part in GENERATORS[spec["generator"]](params).items():
        xz = np.asarray(part.positions).reshape(-1, 3, 3)[:, :, (0, 2)]
        polygons = [tri for t in xz if (tri := Polygon(t)).area > EPS]
        if polygons:
            roles[role] = unary_union(polygons)
    return roles


def openings(built, vocabulary, floors):
    cache, rows = {}, []
    for p in built.placements:
        spec = vocabulary["components"][p.component]
        if spec["generator"] not in {"window", "curtain_wall"}:
            continue
        floor = next(((z, z+h) for z, h in floors if z <= p.z < z+h), None)
        # Do not inskin grade-level entries, arcades, or interior walkable routes.
        if floor is None or floor[0] < 3:
            continue
        params = {**spec["defaults"], **p.params}
        key = p.component, repr(sorted(params.items()))
        if key not in cache:
            cache[key] = projected_parts(spec, params)
        parts = cache[key]
        if "glass" not in parts or "frame" not in parts:
            continue
        roles = {spec["materials"][k]: translate(poly, yoff=p.z) for k, poly in parts.items()}
        c, s = math.cos(p.yaw), math.sin(p.yaw)
        reach = max(abs(x) for part in parts.values() for x in part.bounds[::2])
        rows.append(Opening(np.array([p.x, p.y]), np.array([c, s]), np.array([-s, c]),
                            reach, floor, roles))
    return rows


def projected_ink(opening, origin, tangent, outward, exposed):
    """Clip a window to this cell face with the compiler's original pane alignment."""
    if float(outward @ opening.out) < .35:
        return None
    delta = origin - opening.at
    at = float(delta @ opening.along)
    step = float(tangent @ opening.along)
    if abs(step) < .35 or min(at, at+step) > opening.reach + .5 or max(at, at+step) < -opening.reach - .5:
        return None
    d0, dd = float(delta @ opening.out), float(tangent @ opening.out)
    if abs(dd) <= EPS:
        if abs(d0) > FACE_REACH:
            return None
        lo, hi = 0., 1.
    else:
        a, b = sorted(((-FACE_REACH-d0)/dd, (FACE_REACH-d0)/dd))
        lo, hi = max(a, 0.), min(b, 1.)
    low, high = max(exposed[0], opening.floor[0]), min(exposed[1], opening.floor[1])
    if hi-lo <= EPS or high-low <= EPS:
        return None
    backing = box(lo, low, hi, high)
    # Use the inverse of the face-to-aperture projection; shader colours come
    # from the same shared materials as the original front meshes.
    roles = {mat: backing.intersection(affine_transform(poly, [1/step, 0., 0., 1., -at/step, 0.]))
             for mat, poly in opening.roles.items()}
    return backing, roles


def facet_triangles(poly, origin, tangent, outward):
    part = Part("")
    for p in getattr(poly, "geoms", (poly,)):
        if p.geom_type == "Polygon" and p.area > EPS:
            flat(part, p, 0)
    if not part.positions:
        return None
    u, height, _ = np.asarray(part.positions).T
    # A tiny draw offset avoids z-fighting with the existing exterior nodes.
    xy = origin + u[:, None] * tangent + .007 * outward
    return np.column_stack((xy, height))


def subtract_neighbour(a, b, neighbour):
    """Remove any portion of a shared cell face still behind another building."""
    if neighbour is None:
        return [(a, b)]
    return [(aa, bb) for aa, bb in ((a, min(b, neighbour[0])), (max(a, neighbour[1]), b)) if bb-aa > EPS]


def surfaces(built, grammar, vocabulary, floors, grid, planes, shell_bases, owner):
    wins = openings(built, vocabulary, floors)
    if not wins:
        raise ValueError(f"{built.id}: no supported upper facade windows")
    building = planes["building"]
    top, ground = planes["top"], planes["ground"]
    jj, ii = np.nonzero(building == owner)
    if not len(jj):
        raise ValueError(f"{built.id}: no mapped columns for facade")
    elevations, counts = np.unique(ground[jj, ii], return_counts=True)
    seat = int(elevations[counts.argmax()]) + 1
    win_xy = np.stack([w.at for w in wins])
    window_reach = np.array([w.reach for w in wins]) + FACE_REACH + 1.1
    wall = grammar["wall"]
    out_by_material = defaultdict(list)
    for j, i in zip(jj, ii, strict=True):
        low, high = int(shell_bases[j,i])-seat, int(top[j,i])-seat-1
        if high <= low or high <= 3:
            continue
        centre = np.array([i+grid.x0+.5, j+grid.z0+.5])
        near = np.flatnonzero(np.max(np.abs(win_xy-centre), axis=1) <= window_reach)
        if not len(near):
            continue
        for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            k, l = j+dz, i+dx
            n = np.array([dx, dz])
            tangent = np.array([-dz, dx])
            origin = centre + .5*n - .5*tangent
            neighbor = None
            if 0 <= k < grid.height and 0 <= l < grid.width and building[k, l]:
                neighbor = int(shell_bases[k,l])-seat, int(top[k,l])-seat
            for span in subtract_neighbour(low, high, neighbor):
                clipped = [p for idx in near if (p := projected_ink(wins[idx], origin, tangent, n, span))]
                if not clipped:
                    continue
                remaining = unary_union([p[0] for p in clipped])
                by_role = defaultdict(list)
                for _, roles in clipped:
                    for k, p in roles.items():
                        by_role[k].append(p)
                # Frame polygons take precedence over the glass underneath.
                for mat in sorted(by_role, key=lambda k: vocabulary["materials"][k]["pattern"]["kind"] == "glass"):
                    ink = unary_union(by_role[mat]).intersection(remaining)
                    if (tri := facet_triangles(ink, origin, tangent, n)) is not None:
                        out_by_material[mat].append(tri)
                    remaining = remaining.difference(ink)
                if (tri := facet_triangles(remaining, origin, tangent, n)) is not None:
                    out_by_material[wall].append(tri)
    if not out_by_material:
        raise ValueError(f"{built.id}: compiled facade did not reach an exposed wall")
    return [(mat, np.vstack(parts)) for mat, parts in sorted(out_by_material.items())]

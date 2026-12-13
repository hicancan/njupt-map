"""Distance-loaded Xianlin ground around the immutable pilot surface.

Coordinates here and in Mesh are east, north, up (metres). Only the manifest
and tile keys flip north to Three's south-positive Z. No new ground, trees,
or depth-offset decals are superimposed on the v0.1.2 walking surface.
"""
from __future__ import annotations

from math import ceil, floor

import numpy as np
from scipy.ndimage import gaussian_filter
import shapely as sh

from context import EPS, RULES, coverages
from src.world.format import MISSING


INNER = (-128, -896, 384, -128)  # frozen EN bounds; includes the authored pool cutout
PITCH = 8  # all grid diagonals and material boundaries are noded before sampling


def campus_bounds(scene, size=128):
    """Outward tile cover of the authored campus, clipped to the pinned raster."""
    h = scene.header
    w, s, e, n = sh.total_bounds([scene.polygon(r) for r in scene.layers["campuses"]])
    x, y = h["x0"], h["z0"]
    if not (x <= w < e <= x+h["w"] and y <= s < n <= y+h["h"]):
        raise ValueError("campus outside the pinned grade")
    if size <= 0 or size % PITCH or any(k % size for k in INNER):
        raise ValueError("tile size must align with both the grade and the frozen context")
    return [max(x, floor(w/size)*size), -min(y+h["h"], ceil(n/size)*size),
            min(x+h["w"], ceil(e/size)*size), -max(y, floor(s/size)*size)]


def _border(ground):
    # Entries append more vertices; only the outer boundary of ground is relevant.
    pts = np.asarray(ground["positions_enu"], dtype=float).reshape(-1, 3)
    for side, at in enumerate(INNER):
        axis = side % 2
        edge = pts[pts[:, axis] == at]
        edge = edge[edge[:, 1-axis].argsort()]
        t = edge[:, 1-axis]
        if (len(t) < 2 or t[0] != INNER[1-axis] or t[-1] != INNER[3-axis]
                or not (np.diff(t) > 0).all()):
            raise ValueError("incomplete or ambiguous pilot border")
        yield axis, at, edge


def _surface(scene, field, borders):
    """One global arrangement: road edges cannot snap differently across tiles."""
    layers = coverages(scene, field.envelope)
    lines = [field.envelope.boundary]
    lines.extend(sh.linestrings(edge[:, :2]) for _, _, edge in borders)
    for _, patch in layers:
        lines.extend(part.boundary for part in sh.get_parts(patch) if part.geom_type == "Polygon")
    w, s, e, n = field.bounds

    def ticks(lo, hi):
        return range(ceil(lo/PITCH)*PITCH, floor(hi/PITCH)*PITCH+1, PITCH)

    lines.extend(sh.LineString([(x, s), (x, n)]) for x in ticks(w, e))
    lines.extend(sh.LineString([(w, y), (e, y)]) for y in ticks(s, n))
    lines.extend(sh.LineString([(w, w-k), (e, e-k)]) for k in ticks(w-n, e-s))
    graph = sh.union_all(lines, grid_size=EPS)
    parts = sh.get_parts(sh.polygonize(sh.get_parts(graph)))
    centres = sh.point_on_surface(parts)
    sh.prepare(field)
    keep = sh.covers(field, centres)
    parts, centres = parts[keep], centres[keep]
    # Lower-priority layers first, matching context.controls' first-match rule.
    labels = np.full(len(parts), RULES["layers"]["campuses"], dtype=object)
    for mat, patch in reversed(layers):
        labels[sh.covers(patch, centres)] = mat
    triangles, parents = sh.get_parts(sh.constrained_delaunay_triangles(parts), return_index=True)
    xyz = sh.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3]
    # One canonical index per vertex. Each tile later receives a compact subset.
    en, flat = np.unique(xyz.reshape(-1, 2), axis=0, return_inverse=True)
    faces = flat.reshape(-1, 3)
    a, b, c = xyz.transpose(1, 0, 2)
    area2 = (b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1]) - (b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])
    if (area2 == 0).any() or abs(np.abs(area2).sum()/2-field.area) > .001:
        raise ValueError("degenerate triangles or missing campus area")
    reverse = area2 < 0
    faces[reverse] = faces[reverse, ::-1]
    return en, faces, labels[parents]


def _elevations(scene, en, faces, mats, borders):
    """Use the shared raster datum; its ground under a lake is the bed, not the surface."""
    h = scene.header
    water, raw = scene.planes["water"], scene.planes["ground"]
    grade = gaussian_filter(np.where(water == MISSING, raw, water).astype(float), sigma=2.)
    x, y = en.T
    i, j = (en // PITCH * PITCH).astype(int).T
    u, v = (x-i)/PITCH, (y-j)/PITCH

    def sample(e, n):
        # Mirror the four adjoining raster cell-centre samples of the pilot.
        a = (e-h["x0"]).clip(1, h["w"]-1)
        b = (n-h["z0"]).clip(1, h["h"]-1)
        return (grade[b, a]+grade[b-1, a]+grade[b, a-1]+grade[b-1, a-1])*.25+.5

    up = (sample(i, j)*(1-np.maximum(u, v))
          + sample(i+PITCH, j+PITCH)*np.minimum(u, v)
          + sample(i+(u>v)*PITCH, j+(v>u)*PITCH)*np.abs(u-v))
    wet = faces[mats == "water"]
    if len(wet):
        levels = {p["water"]: p["water_level_m"]-h["datum_height_m"]
                  for row in scene.layers["terrain"] if "water" in (p := row["properties"])}
        east, north = en[wet].mean(axis=1).T
        assigned = np.zeros(len(wet), dtype=bool)
        for row in scene.layers["waters"]:
            lake = sh.set_precision(scene.polygon(row), EPS)
            mask = sh.contains_xy(lake, east, north)
            up[wet[mask]] = levels[row["properties"]["id"]]
            assigned |= mask
        if not assigned.all():
            raise ValueError("water triangle without surveyed water level")
    # The outer TIN must contain *every* old breakpoint; new material and cell
    # splits between them lie on the old segment, not a second grade estimate.
    for axis, at, edge in borders:
        t = edge[:, 1-axis]
        on = (en[:, axis] == at) & (en[:, 1-axis] >= t[0]) & (en[:, 1-axis] <= t[-1])
        samples = en[on, 1-axis]
        if not np.isin(t, samples).all():
            raise ValueError("lost pilot edge vertex")
        up[on] = np.interp(samples, t, edge[:, 2])
    return np.column_stack([en, up.round(6)])


def iter_terrain_tiles(scene, ground, size=128):
    """Yield (col, row, context JSON) for just the new, independently fetched ground."""
    w, nz, e, sz = campus_bounds(scene, size)
    envelope = sh.box(w, -sz, e, -nz)
    if not envelope.covers(sh.box(*INNER)):
        raise ValueError("campus cover does not enclose the pilot")
    field = envelope.difference(sh.box(*INNER))
    borders = list(_border(ground))
    en, faces, mats = _surface(scene, field, borders)
    vertices = _elevations(scene, en, faces, mats, borders)
    keys = np.floor(en[faces].mean(axis=1)*[1, -1]/size).astype(int)
    for col, row in np.unique(keys, axis=0).tolist():
        use = (keys[:, 0] == col) & (keys[:, 1] == row)
        ids, ijk = np.unique(faces[use], return_inverse=True)
        positions = vertices[ids]
        lo, hi = positions[:, :2].min(axis=0), positions[:, :2].max(axis=0)
        if not (col*size <= lo[0] < hi[0] <= (col+1)*size and
                row*size <= -hi[1] < -lo[1] <= (row+1)*size):
            raise ValueError("triangle crosses a tile edge")
        names, groups = mats[use], []
        for name in np.unique(names):
            mat = scene.materials[name]
            indices = ijk.reshape(-1, 3)[names == name].ravel().tolist()
            groups.append(dict(id=name, color=mat["base_color"], roughness=mat["roughness"],
                               indices=indices, ground_triangles=len(indices)//3, support=name != "water"))
        yield col, row, dict(schema="world-three-context/v1",
                            positions_enu=positions.ravel().tolist(), groups=groups)

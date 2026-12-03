"""The ground from the map's own layers: each class of surface laid over the one below, cut into tiles."""
from __future__ import annotations

from collections import defaultdict
from shapely import STRtree, union_all
from shapely.geometry import LineString, Polygon, box as rect, shape
from shapely.ops import transform

from .landmarks import surface_details
from .mesh import Part, flat

TILE_M = 256.
STEP_M = .02          # each later layer lies this much higher, so nothing fights for the same depth


def surfaces(layers: dict, local, rules: dict, area: Polygon):
    """[(material, Polygon, z)] in drawing order, clipped to area."""
    out = []
    for z_index, name in enumerate(rules['order']):
        z = z_index * STEP_M
        if name == 'ways':
            by_material = {}
            for f in layers['ways']:
                rule = rules['ways'].get(f['properties']['kind'])
                if not rule:
                    continue
                line = local(shape(f['geometry']))
                if not line.intersects(area):
                    continue
                by_material.setdefault(rule['material'], []).append(line.buffer(rule['width_m'] / 2, cap_style=2, join_style=2))
            for material, pieces in sorted(by_material.items()):
                out += [(material, g, z) for g in polygons(union_all(pieces).intersection(area))]
            continue
        material = rules['layers'][name]
        for f in layers[name]:
            g = local(shape(f['geometry']))
            if g.intersects(area):
                out += [(material, piece, z) for piece in polygons(g.intersection(area))]
    out.extend(surface_details(layers, local, rules.get('landmark_detail'), area))
    return out


def polygons(g):
    if g.is_empty:
        return []
    if g.geom_type == 'Polygon':
        return [g]
    return [p for p in getattr(g, 'geoms', []) if p.geom_type == 'Polygon' and p.area > .5]


def tiles(pieces, bounds):
    """{(i, j): {material: Part}}, each tile's pattern coordinates measured from its own corner."""
    minx, miny, maxx, maxy = bounds
    out = {}
    # Dissolve at each authored elevation before simplification and clipping. Adjacent
    # cells therefore receive the same edge intersections; water/road/grass do not mix.
    groups = defaultdict(list)
    for material, polygon, z in pieces:
        groups[material, z].append(polygon)
    patches = [(material, z, p) for (material, z), group in sorted(groups.items())
               for p in polygons(union_all(group).simplify(.25, preserve_topology=True))]
    tree = STRtree([p for _, _, p in patches])
    i0, j0 = int(minx // TILE_M), int(miny // TILE_M)
    i1, j1 = int(maxx // TILE_M), int(maxy // TILE_M)
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            cell = rect(i * TILE_M, j * TILE_M, (i + 1) * TILE_M, (j + 1) * TILE_M)
            for index in sorted(tree.query(cell, predicate="intersects")):
                material, z, polygon = patches[index]
                for piece in polygons(polygon.intersection(cell)):
                    flat(out.setdefault((i, j), {}).setdefault(material, Part(material)), piece, z)
    return out

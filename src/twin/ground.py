"""The ground from the map's own layers: each class of surface laid over the one below, cut into tiles."""
from __future__ import annotations

from collections import defaultdict
from shapely import STRtree, union_all
from shapely.geometry import LineString, Point, Polygon, box as rect, shape
from shapely.geometry.polygon import orient

from .landmarks import surface_details
from .mesh import Part, flat
from .terrain import DrapedPart, Water

TILE_M = 256.
STEP_M = .02          # each later layer lies this much higher, so nothing fights for the same depth


def surfaces(layers: dict, local, rules: dict, area: Polygon, *, terrain=None):
    """[(material, Polygon, z)] in drawing order, clipped to area."""
    out = []
    depressed = set(rules.get('lake_relief', {}))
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
        if name == 'waters' and terrain is not None and terrain.active:
            continue  # every waterbody gets exactly one horizontal elevation
        for f in layers[name]:
            if name == 'waters' and f['properties']['id'] in depressed:
                continue
            g = local(shape(f['geometry']))
            if g.intersects(area):
                out += [(material, piece, z) for piece in polygons(g.intersection(area))]
    out.extend(surface_details(layers, local, rules.get('landmark_detail'), area))
    return out


def polygons(g, small=.5):
    if g.is_empty:
        return []
    if g.geom_type == 'Polygon':
        return [g]
    return [p for p in getattr(g, 'geoms', []) if p.geom_type == 'Polygon' and p.area > small]


def lake_relief(layers, local, rules):
    specs = rules.get('lake_relief', {})
    return [(local(shape(f['geometry'])).simplify(.25, preserve_topology=True),
             specs[f['properties']['id']])
            for f in layers['waters'] if f['properties']['id'] in specs]


def level_waters(layers, local, rules, terrain, area):
    authored = rules.get('lake_relief', {})
    entries = []
    seen = set()
    for f in layers['waters']:
        key = f['properties']['id']
        spec = authored.get(key)
        full = local(shape(f['geometry'])).simplify(.25 if spec else .36, preserve_topology=True)
        calibrated = terrain.water_m.get(key)
        if calibrated:
            spot, z = calibrated
            if not full.covers(spot):
                raise ValueError(f'{key}: water-level control lies outside its waterbody')
            seen.add(key)
        else:
            lo, _ = terrain.grade_range(full.boundary)
            # Small unmapped-level ponds are conservative standing water;
            # bridge geometry and pool margins are supplied separately.
            z = lo - (spec['drop_m'] if spec else .08)
        if not full.intersects(area):
            continue
        for p in polygons(full.intersection(area)):
            entries.append((Water(p, z), spec))
    if terrain.water_m.keys() - seen:
        raise ValueError('water level without a mapped surface')
    return entries


def _shore_mesh(part, lake, cell, bottom, top, terrain=None):
    # Face the lake. The bank uses one continuous outline and distance axis;
    # cutting the line into tiles must not restart the masonry pattern.
    for p in polygons(lake):
        oriented = orient(p, 1)
        for ring in (oriented.exterior, *oriented.interiors):
            distance = 0.
            coords = list(ring.coords)
            for a, b in zip(coords, coords[1:]):
                edge = LineString([a,b])
                segment = edge.intersection(cell)
                if segment.geom_type == 'LineString' and segment.length:
                    aa, bb = segment.coords[0], segment.coords[-1]
                    from_a, from_b = edge.project(segment.interpolate(0)), edge.project(segment.interpolate(segment.length))
                    if from_b < from_a:
                        aa, bb = bb, aa
                    pts = terrain.edge_points(LineString([aa,bb])) if terrain is not None else [aa,bb]
                    for c,d in zip(pts,pts[1:]):
                        u0,u1 = distance+edge.project(Point(c)),distance+edge.project(Point(d))
                        ctop,dtop = ((max(bottom,terrain.ground(*q)+top) for q in (c,d))
                                     if terrain is not None else (top,top))
                        if max(ctop,dtop)-bottom > 1e-5:
                            part.quad((*d,bottom),(*c,bottom),(*c,ctop),(*d,dtop),
                                      (u1,bottom),(u0,bottom),(u0,ctop),(u1,dtop))
                distance += edge.length


def tiles(pieces, bounds, relief=(), linework=(), *, terrain=None, water=()):
    """{(i, j): {material: Part}}, each tile's pattern coordinates measured from its own corner."""
    minx, miny, maxx, maxy = bounds
    out = {}
    # Dissolve at each authored elevation before simplification and clipping. Adjacent
    # cells therefore receive the same edge intersections; water/road/grass do not mix.
    groups = defaultdict(list)
    for material, polygon, z in pieces:
        if terrain is not None and material == 'grass' and z in (0.,STEP_M):
            z = 0.  # The campus base and mapped grass share one opaque surface.
        groups[material, z].append(polygon)
    # Keep narrow painted lines and clipped stripe ends. The 25 cm ground
    # decimation applied to broad layers would erase 10 cm markings.
    threshold = lambda material,z: .012 if (material,z) in linework else .5
    patches = [(material, z, p) for (material, z), group in sorted(groups.items())
               for p in polygons(union_all(group).simplify(
                   .017 if (material,z) in linework else .25, preserve_topology=True), threshold(material,z))]
    if relief or water:
        basin = union_all([g for g,_ in relief]+[w.polygon for w,_ in water])
        # All strata use the same final cut, after simplification, so none of
        # the underlying grass/roads can z-fight with or cover the lower water.
        patches = [(material,z,piece) for material,z,p in patches
                   for piece in polygons(p.difference(basin),threshold(material,z))]
        patches += [(spec['water_material'], spec['bank_z_m']-spec['drop_m'], p)
                    for g,spec in relief for p in polygons(g)]
        patches += [(spec['water_material'] if spec else 'water', w.height_m, w.polygon)
                    for w,spec in water]
    retaining = [(g,spec['bank_z_m']-spec['drop_m'],spec) for g,spec in relief]
    retaining.extend((w.polygon,w.height_m,spec) for w,spec in water if spec)
    tree = STRtree([p for _, _, p in patches])
    i0, j0 = int(minx // TILE_M), int(miny // TILE_M)
    i1, j1 = int(maxx // TILE_M), int(maxy // TILE_M)
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            cell = rect(i * TILE_M, j * TILE_M, (i + 1) * TILE_M, (j + 1) * TILE_M)
            patch_parts = {}
            for index in sorted(tree.query(cell, predicate="intersects")):
                material, z, polygon = patches[index]
                for piece in polygons(polygon.intersection(cell),threshold(material,z)):
                    if terrain is not None and material != 'water':
                        if material not in patch_parts:
                            patch_parts[material] = DrapedPart(material, terrain)
                        terrain.drape(patch_parts[material],piece,z)
                    else:
                        flat(patch_parts.setdefault(material,Part(material)),piece,z)
            for lake,bottom,spec in retaining:
                if lake.boundary.intersects(cell):
                    wall = patch_parts.setdefault(spec['wall_material'], Part(spec['wall_material']))
                    _shore_mesh(wall,lake,cell,bottom,spec['bank_z_m'],terrain)
            kept = {m:p for m,p in patch_parts.items() if len(p)}
            if kept:
                out[i,j] = kept
    return out

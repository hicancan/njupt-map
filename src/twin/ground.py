"""The ground from the map's own layers: each class of surface laid over the one below, cut into tiles."""
from __future__ import annotations

from collections import defaultdict
import json
from shapely import STRtree, union_all
from shapely.geometry import LineString, Point, Polygon, box as rect, shape
from shapely.geometry.polygon import orient
from shapely.ops import substring

from .landmarks import surface_details
from .mesh import Part, flat
from .terrain import DrapedPart, GradeTie, Terrain, Water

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
    """Bind each real map polygon to its one explicit level, with no runtime guesses."""
    authored = rules.get('lake_relief', {})
    entries = []
    seen = set()
    for f in layers['waters']:
        key = f['properties']['id']
        spec = authored.get(key)
        full = local(shape(f['geometry'])).simplify(.25 if spec else .36, preserve_topology=True)
        if key not in terrain.water_m:
            raise ValueError(f'{key}: missing authored water level')
        spot,z = terrain.water_m[key]
        if not full.covers(spot):
            raise ValueError(f'{key}: water-level control lies outside its waterbody')
        seen.add(key)
        if not full.intersects(area):
            continue
        for p in polygons(full):
            if p.intersects(area):
                entries.append((Water(p,z,terrain.bank_m[key],p.intersection(area)),spec))
    if terrain.water_m.keys() - seen:
        raise ValueError('water level without a mapped surface')
    return entries


def grade_ties(terrain, waters, layers, local, settings):
    """Apply retaining levels and dry apron grade as part of the same ground mesh."""
    # Only constructed banks have a positive reveal. Natural water meets the
    # grade at water level, not an invented raised masonry wall.
    kept = None
    for w,spec in sorted(waters,key=lambda e:e[1] is None):
        width = spec['blend_m'] if spec else min(25.,max(4.,w.polygon.area**.5*.28))
        apron = spec.get('crest_apron_m',0.) if spec else .65
        crest = w.polygon.buffer(apron,quad_segs=1).simplify(.5 if spec else .26,preserve_topology=True)
        terrain.constrain(GradeTie(crest,w.crest_m,width),kept)
        kept = crest if kept is None else kept.union(crest)

    shapes = {f['properties']['id']:local(shape(f['geometry']))
              for k in ('greens','ways','buildings') for f in layers[k]}
    for s in settings.get('aprons', []):
        route = shapes[s['route']]
        connector = shapes[s['connector']]
        terminal = Point(connector.coords[0])
        if route.distance(terminal)>.05:
            terminal = Point(connector.coords[-1])
        if route.distance(terminal)>.05:
            raise ValueError('a grade connector must meet its apron approach')
        approach = substring(route,route.project(terminal),route.length)
        low_edge = shapes[s['green']].boundary.intersection(
            approach.buffer(s['edge_reach_m'],cap_style='flat'))
        if low_edge.is_empty:
            raise ValueError('apron approach does not run past the named lower verge')
        core = union_all((connector.buffer(s['walk_width_m']/2,quad_segs=2),
                         approach.buffer(s['road_width_m']/2,quad_segs=2),
                         low_edge.buffer(s['verge_width_m']/2,quad_segs=2)))
        z,_ = terrain.grade_range(shapes[s['building']])
        terrain.constrain(GradeTie(core,z,s['blend_m']),kept)
        kept = core if kept is None else kept.union(core)


def mapped_terrain(map_dir, layers, local, area, *, water_styles=None):
    """Load the same authored physical surface for scene and walking routes."""
    terrain = Terrain.load(map_dir / 'layers' / 'terrain.geojson', local)
    if not terrain.active:
        return terrain, []
    settings = json.loads((map_dir / 'terrain-grade.json').read_bytes())
    styles = water_styles or {}
    lake_grade = {
        key: {**{k: v for k, v in styles.get(key, {}).items() if k in ('water_material', 'wall_material')}, **value}
        for key, value in settings['lake_relief'].items()
    }
    entries = level_waters(layers, local, {'lake_relief': lake_grade}, terrain, area)
    terrain.set_water([water for water, _ in entries])
    grade_ties(terrain, entries, layers, local, settings)
    return terrain, entries


def _shore_mesh(part, lake, cell, bottom, top):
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
                    u0,u1 = distance+edge.project(Point(aa)),distance+edge.project(Point(bb))
                    if top-bottom > 1e-5:
                        part.quad((*bb,bottom),(*aa,bottom),(*aa,top),(*bb,top),
                                  (u1,bottom),(u0,bottom),(u0,top),(u1,top))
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
        patches += [(spec['water_material'], spec.get('bank_z_m',.08)-spec.get('drop_m',.5),p)
                    for g,spec in relief for p in polygons(g)]
        patches += [(spec['water_material'] if spec else 'water', w.height_m, p)
                    for w,spec in water for p in polygons(w.polygon if w.visible is None else w.visible)]
    retaining = [(g,spec.get('bank_z_m',.08)-spec.get('drop_m',.5),spec.get('bank_z_m',.08),spec)
                 for g,spec in relief]
    retaining.extend((w.polygon,w.height_m,w.crest_m,spec) for w,spec in water if spec)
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
            for lake,bottom,top,spec in retaining:
                if lake.boundary.intersects(cell):
                    wall = patch_parts.setdefault(spec['wall_material'], Part(spec['wall_material']))
                    _shore_mesh(wall,lake,cell,bottom,top)
            kept = {m:p for m,p in patch_parts.items() if len(p)}
            if kept:
                out[i,j] = kept
    return out

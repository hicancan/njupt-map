"""Compile map/layers and twin/ into build/twin/.

    uv run python -m src.twin [--out build/twin]

Every building gets a coarse mass in the eager section (all the first frame draws); shared component meshes go in the
palette section, fetched with the first chunks; buildings with a grammar in twin/buildings/ also get their
detailed geometry in the 128 m chunk their centre falls in.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from shapely.geometry import Point, shape

from ..map.authored import M_TO_WGS, ROOT, _local, load_layers
from . import building as grammar_mod
from .academic import mapped_shells
from .coarse import coarse_parts
from .components import GENERATORS
from .courtyard import courtyard_surfaces
from .forecourt import layout as forecourt_layout
from .gateways import layout as gateway_layout
from .glazing import partition_glass
from .ground import grade_ties, lake_relief, level_waters, surfaces, tiles
from .materials import resolve_wall_tones
from .planting import plant
from .room_windows import WindowRooms
from .place_anchors import located_places
from .site_furniture import layout as furniture_layout
from .sports import layout as sport_layout, tiled_faces
from .terrain import Terrain
from . import ground_life, world_context
from .pack import COARSE, NONE, Instance, Section, mesh_from, write

TWIN = ROOT / 'twin'
CHUNK_M = 128.


def load_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def origin_of(layers):
    c = _local(shape(layers['campuses'][0]['geometry']), [0, 0]).centroid.coords[0]
    return [round(c[0], 3), round(c[1], 3)]


def resolve(slots: dict, wall: str):
    return {k: (wall if v == '@wall' else v) for k, v in slots.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, default=ROOT / 'build' / 'twin')
    parser.add_argument('--label-parts', action='store_true',
                        help='separate declared architectural subjects in an ID-pass pack; coordinates and surface parameters stay identical')
    parser.add_argument('--world-report', type=Path,
                        help='write exterior-context and illustrative-prop counts separately from the scene')
    args = parser.parse_args()

    layers = load_layers(ROOT)
    forms = load_json(ROOT / 'map' / 'layers' / 'building_forms.geojson')['features']
    origin = origin_of(layers)
    local = lambda g: _local(g, origin)
    landscape = TWIN / 'landscape'
    rules = load_json(landscape / 'ground.json')
    campus = local(shape(layers['campuses'][0]['geometry']))
    area = campus.buffer(250)
    terrain = Terrain.load(ROOT / 'map' / 'layers' / 'terrain.geojson', local)
    water_surfaces = level_waters(layers, local, rules, terrain, area) if terrain.active else []
    terrain.set_water([w for w, _ in water_surfaces])
    if terrain.active:
        grade_path = landscape / 'terrain.json'
        grade_ties(terrain, water_surfaces, layers, local, load_json(grade_path) if grade_path.is_file() else {})
    vocabulary = {'materials': load_json(TWIN / 'vocabulary' / 'materials.json'),
                  'components': load_json(TWIN / 'vocabulary' / 'components.json')}
    from .lettering import load as load_signs
    vocabulary['glyphs'] = load_signs(TWIN / 'vocabulary' / 'glyphs', vocabulary['materials'])
    world_templates = {**GENERATORS, **ground_life.GENERATORS, 'context-pane': world_context.pane}
    vocabulary['components'].update({**world_context.PREFABS, **ground_life.PREFABS})
    grammars = {g['id']: g for g in (load_json(p) for p in sorted((TWIN / 'buildings').glob('*.json')))}

    from .residence import resolve as resolve_residences
    profiles = TWIN / 'buildings' / '_profiles' / 'residences.json'
    if profiles.exists():
        grammars = resolve_residences(grammars, load_json(profiles))

    grammars = resolve_wall_tones(vocabulary['materials'], grammars)
    masses, form_ids = {}, {}
    mass_labels = {}
    labelled_forms = {fid: label for grammar in grammars.values()
                      for label, ids in grammar.get('observation_parts', {}).items() for fid in ids} if args.label_parts else {}
    if labelled_forms.keys() - {f['properties']['id'] for f in forms}:
        raise ValueError('an observation part names a missing mapped volume')
    for f in forms:
        p = f['properties']
        g = local(shape(f['geometry']))
        for polygon in getattr(g, 'geoms', [g]):
            mass = polygon, float(p['base']), float(p['top'])
            masses.setdefault(p['building'], []).append(mass)
            form_ids.setdefault(p['building'], {}).setdefault(p['id'], []).append(mass)
            if p['id'] in labelled_forms:
                mass_labels.setdefault(p['building'], {})[mass] = labelled_forms[p['id']]
    records = {f['properties']['id']: f for f in layers['buildings']}
    entrances = {f['properties']['id']: local(shape(f['geometry'])) for f in layers['entrances']}
    rooms = [(f['properties']['id'], f['properties']['parent'], local(shape(f['geometry']))) for f in layers['rooms']]
    plates = {f['properties']['parent']: local(shape(f['geometry'])) for f in layers['floor_plates']}
    cores = defaultdict(list)
    for f in layers['cores']:
        cores[f['properties']['parent']].append(local(shape(f['geometry'])))
    window_rooms = WindowRooms(rooms, plates, cores)
    footprints = {bid: local(shape(f['geometry'])) for bid, f in records.items()}
    centres = {bid: g.centroid.coords[0] for bid, g in footprints.items()}
    base_z = {bid: terrain.grade_range(g)[0] for bid, g in footprints.items()}
    building_ids = sorted(records)
    building_index = {b: i for i, b in enumerate(building_ids)}
    room_ids = sorted(r[0] for r in rooms)
    room_index = {r: i for i, r in enumerate(room_ids)}

    unknown = set(grammars) - set(records)
    if unknown:
        raise SystemExit(f'grammar for buildings the map does not have: {sorted(unknown)}')

    # 1. build every building with a grammar
    built = {}
    for bid, g in grammars.items():
        if bid not in masses:
            raise SystemExit(f'{bid} has no building_forms masses')
        if g.get('map_clearance'):
            from .public_halls import sheltered_masses
            masses[bid] = sheltered_masses(masses[bid], float(records[bid]['properties']['min_height_m']))
        shells = masses[bid]
        if g.get('shell_profile') == 'mapped-footprint':
            footprint = footprints[bid]
            shells = mapped_shells(bid, footprint, shells, g.get('courtyard_override'))
        built[bid] = grammar_mod.build(g, records[bid]['properties'], shells, entrances, rooms, vocabulary,
                                       form_ids[bid], mass_labels.get(bid, {}) if args.label_parts else None,
                                       window_rooms=window_rooms)
        if terrain.active and not (g.get('map_clearance') or g.get('mass_finishes')):
            material = g.get('plinth', {}).get('material', 'stone-dark-grey')
            # Keep the decoration on land; no skirt around the lakeside deck or open portal.
            grade_shell = next((p for p,b,t in shells if b <= .01 and t > 2.0), None)
            if grade_shell is not None and terrain.grade_range(grade_shell)[1]-base_z[bid] >= .35:
                terrain.foundation(built[bid].part(material), grade_shell, base_z[bid])

    # 2. authored exceptions reserve their placements before inferred planting
    world_path = landscape / 'world-context.json'
    exterior = world_context.layout(layers, local, campus, area, rules,
                                    load_json(world_path) if world_path.exists() else {}, CHUNK_M,
                                    terrain=terrain if terrain.active else None)
    authored_trees = [(local(shape(f['geometry'])), f['properties'])
                      for f in load_json(landscape / 'trees.geojson')['features']]
    planting = landscape / 'planting.json'
    courtyards = [(bid, local(shape(records[bid]['geometry'])), g['courtyard_planting'])
                  for bid, g in grammars.items() if 'courtyard_planting' in g]
    forecourt_path = landscape / 'forecourts.json'
    plaza_entries = load_json(forecourt_path) if forecourt_path.exists() else []
    forecourts, front_beds = forecourt_layout(layers, local, plaza_entries, rules)
    residence_yards = landscape / 'residence-yards.json'
    residence_beds = []
    if residence_yards.exists():
        from .residence import yards
        residence_beds = yards(layers, local, load_json(residence_yards))
    woodlands = landscape / 'woodlands.json'
    site_path = landscape / 'site-furniture.json'
    furniture_specs = load_json(site_path) if site_path.exists() else []
    landscape_parts, landscape_placements = furniture_layout(
        layers, local, rules, plaza_entries, forecourts, furniture_specs)
    sport_file = landscape / 'sports.json'
    sports = sport_layout(layers, local, rules, load_json(sport_file) if sport_file.exists() else [])
    landscape_placements.extend(sports.items)
    gate_path = landscape / 'gates.json'
    if gate_path.exists():
        landscape_placements.extend(gateway_layout(layers, local, load_json(gate_path)))
    inferred_trees = plant(layers, local, rules, load_json(planting) if planting.exists() else {},
                           campus, fixed=[pt for pt, _ in authored_trees], courtyards=courtyards,
                           front_beds=front_beds, residence_beds=residence_beds, woodlands=load_json(woodlands) if woodlands.exists() else [])
    for pt, p in authored_trees + inferred_trees:
        params = {'height_m': float(round(p['height_m'])), 'crown_m': float(round(p['crown_m'])), 'seed': int(p.get('seed', 0)) % 3}
        component = f"tree-{p['species']}" + ('-autumn' if p.get('autumn') else '')
        landscape_placements.append(grammar_mod.Placement(component, params, pt.x, pt.y, 0., p.get('yaw',0.)))

    life_path = landscape / 'ground-life.json'
    ground_props, flower_faces, life_report = ground_life.lay(
        layers, local, campus, rules, load_json(life_path) if life_path.exists() else {},
        furniture_specs, plaza_entries, forecourts, landscape_placements)
    landscape_placements.extend(ground_props)

    if terrain.active:
        for pl in landscape_placements:
            pl.z += terrain.height(pl.x,pl.y)

    # 3. the palette: each distinct component, parameters and materials once
    def key_of(pl, wall):
        spec = vocabulary['components'][pl.component]
        params = grammar_mod.quantize({**spec['defaults'], **pl.params})
        slots = resolve(spec['materials'], wall)
        if pl.observation_part:
            slots = {slot: f'{material}@{pl.observation_part}' for slot, material in slots.items()}
        return json.dumps([pl.component, params, slots], ensure_ascii=False, sort_keys=True), spec, params, slots
    uses = {}
    keys = {}
    keyed = []                                   # (bid or None, placement, key, chunk anchor)
    for bid, b in built.items():
        for pl in b.placements:
            k = key_of(pl, grammars[bid].get('wall', 'tile-white'))
            keys[k[0]] = k
            uses[k[0]] = uses.get(k[0], 0) + 1; keyed.append((bid, pl, k, centres[bid]))
    for pl, anchor in [*((p,(p.x,p.y)) for p in landscape_placements), *exterior.placements]:
        k = key_of(pl, 'tile-white')
        keys[k[0]] = k
        uses[k[0]] = uses.get(k[0], 0) + 1; keyed.append((None, pl, k, anchor))

    # Subobject annotation is orthogonal to appearance. Reserve only aliases
    # actually emitted, and only in a separately requested diagnostic pack.
    if args.label_parts:
        materials = vocabulary['materials']
        emitted = {m for b in built.values() for m in set(b.unique) | set(b.coarse)}
        emitted.update(m for _, _, _, slots in keys.values() for m in slots.values())
        for m in sorted(emitted):
            if '@' in m:
                base, role = m.rsplit('@', 1)
                materials[m] = {**materials[base], 'source_material': base, 'observation_part': role}
    material_ids = {name: i for i, name in enumerate(sorted(vocabulary['materials']))}
    generated = {}
    def parts_of(k):
        if k[0] not in generated:
            _, spec, params, slots = k
            generated[k[0]] = [(slots[slot], part) for slot, part in world_templates[spec['generator']](params).items() if len(part)]
        return generated[k[0]]

    palette, eager = Section(), Section()
    palette_ids = {}                             # (key, slot index) -> global mesh id
    for k_text in sorted(t for t, n in uses.items() if n >= 2 and keys[t][1].get('delivery') != 'local'):
        k = keys[k_text]
        for s, (material, part) in enumerate(parts_of(k)):
            palette_ids[(k_text, s)] = len(palette.meshes)
            palette.meshes.append(mesh_from(part, material_ids[material], palette=True))
    palette_count = len(palette.meshes)

    # 4. eager: ground tiles and every building's coarse mass
    ground = surfaces(layers, local, rules, area, terrain=terrain) + list(courtyard_surfaces(courtyards, rules)) + forecourts + landscape_parts
    linework = {(material,z) for material,_,z in landscape_parts if material != 'asphalt'}
    soup = tiles(ground, area.bounds, relief=() if terrain.active else lake_relief(layers, local, rules),
                 linework=linework, terrain=terrain if terrain.active else None, water=water_surfaces)
    for (i, j), by_material in sorted(soup.items()):
        corner = (i * 256., j * 256., 0.)
        for material, part in sorted(by_material.items()):
            eager.instances.append(Instance(palette_count + len(eager.meshes), *corner))
            eager.meshes.append(mesh_from(part, material_ids[material], corner))
    for bid in building_ids:
        if bid not in masses:
            continue
        g = grammars.get(bid, {})
        coarse = coarse_parts(masses[bid], g.get('wall', 'tile-white'), g.get('roof', {}).get('material', 'roof-membrane'),
                              clearance_soffit=g.get('map_clearance', False))
        cx, cy = centres[bid]
        for material, part in sorted(coarse.items()):
            eager.instances.append(Instance(palette_count + len(eager.meshes), cx, cy, base_z[bid], building=building_index[bid], flags=COARSE))
            eager.meshes.append(mesh_from(part, material_ids[material], (cx, cy, 0.), receiver='building'))

    # 5. chunks: detailed buildings and trees by where their centre falls
    chunks = {}
    def chunk_at(x, y):
        key = (math.floor(x / CHUNK_M), math.floor(y / CHUNK_M))
        return chunks.setdefault(key, {'section': Section(), 'buildings': set()})
    for groups in (tiled_faces(sports.faces + flower_faces, CHUNK_M,
                                terrain if terrain.active else None), exterior.faces):
        for (i,j), parts in sorted(groups.items()):
            cx,cy=(i+.5)*CHUNK_M,(j+.5)*CHUNK_M
            section=chunk_at(cx,cy)['section']
            for material,part in sorted(parts.items()):
                section.instances.append(Instance(palette_count+len(section.meshes),cx,cy,0.))
                section.meshes.append(mesh_from(part,material_ids[material],(cx,cy,0.)))
    for (x,y,z),parts in exterior.shells:
        section=chunk_at(x,y)['section']
        for part in parts:
            section.instances.append(Instance(palette_count+len(section.meshes), x,y,z,
                                              flags=world_context.CONTEXT_BUILDING))
            section.meshes.append(mesh_from(part,material_ids[part.material],(x,y,z)))
    for bid, b in built.items():
        cx, cy = centres[bid]
        ch = chunk_at(cx, cy); ch['buildings'].add(building_index[bid])
        for material, part in sorted(b.unique.items()):
            ch['section'].instances.append(Instance(palette_count + len(ch['section'].meshes), cx, cy, base_z[bid], building=building_index[bid]))
            ch['section'].meshes.append(mesh_from(part, material_ids[material], (cx, cy, 0.), receiver='building'))
    for bid, pl, k, anchor in keyed:
        ch = chunk_at(*anchor)
        tag = NONE if bid is None else building_index[bid]
        z = pl.z if bid is None else pl.z + base_z[bid]
        room = room_index.get(pl.room, NONE) if pl.room else NONE
        local_meshes = ch.setdefault('mesh_refs', {})
        flags = world_context.CONTEXT_BUILDING if pl.component == 'context-pane' else 0
        for s, (material, part) in enumerate(parts_of(k)):
            if pl.pane_rooms and vocabulary['materials'][material].get('emission') == 'room':
                # Only an already divided vertical opening can enter this branch.
                # Store subpanes locally; eager geometry and palette ordering stay identical.
                panes = partition_glass(k[1]['generator'], k[2], part)
                for j, (pane, owner) in enumerate(zip(panes, pl.pane_rooms, strict=True)):
                    ref = k[0], s, j
                    if ref not in local_meshes:
                        local_meshes[ref] = palette_count + len(ch['section'].meshes)
                        ch['section'].meshes.append(mesh_from(pane, material_ids[material]))
                    ch['section'].instances.append(Instance(local_meshes[ref], pl.x, pl.y, z, pl.yaw,
                                                             tag, room_index[owner] if owner else NONE))
                continue
            if (k[0], s) in palette_ids:
                mesh = palette_ids[(k[0], s)]
            elif (k[0], s) in local_meshes:
                mesh = local_meshes[k[0], s]
            else:
                mesh = palette_count + len(ch['section'].meshes)
                local_meshes[k[0], s] = mesh
                is_window = k[1]['generator'] in ('window', 'curtain_wall')
                ch['section'].meshes.append(mesh_from(part, material_ids[material], receiver='window' if is_window else None))
            ch['section'].instances.append(Instance(mesh, pl.x, pl.y, z, pl.yaw, tag, room, flags))

    manifest = {
        'crs': 'EPSG:32650',
        'origin_easting_northing': origin, 'origin_lonlat': [round(v, 7) for v in M_TO_WGS(*origin)],
        'buildings': building_ids, 'rooms': room_ids,
        'place_anchors': located_places(layers, records, masses, grammars, local, base_z),
        'materials': [{'id': name, **vocabulary['materials'][name]} for name in sorted(vocabulary['materials'])],
    }
    if terrain.active:
        manifest['vertical_datum'] = terrain.datum
    ordered = [(f'{i}_{j}', (i * CHUNK_M, j * CHUNK_M, (i + 1) * CHUNK_M, (j + 1) * CHUNK_M), sorted(c['buildings']), c['section'])
               for (i, j), c in sorted(chunks.items())]
    size = write(args.out, manifest, palette, eager, ordered)
    if args.world_report:
        args.world_report.parent.mkdir(parents=True, exist_ok=True)
        args.world_report.write_text(json.dumps({'context': exterior.report, 'ground': life_report}, ensure_ascii=False, indent=2)+'\n',
                                     encoding='utf-8')
    instances = sum(len(c[3].instances) for c in ordered)
    uncompressed = sum(r['raw_length'] for r in [manifest['eager'], manifest['palette'], *manifest['chunks']])
    print(f"twin: {len(built)} detailed buildings, {palette_count} palette meshes, {len(ordered)} chunks, "
          f"{instances} chunk instances; compressed eager {manifest['eager']['length']:,} B, "
          f"palette {manifest['palette']['length']:,} B, pack {size:,} B ({uncompressed:,} B decoded)")


if __name__ == '__main__':
    main()

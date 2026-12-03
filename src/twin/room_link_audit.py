"""Offline QA of authored room/floor/window identities, with counts only. Never reads schedules."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from ..map.authored import ROOT
from twinview_compile.pack import NONE, load_pack, read_packed_section, validate_pack


def coverage(manifest, blob, parents, *, lit_ids=None):
    """Check both shared palette and section-local geometry; never infer an interior from a light."""
    validate_pack(manifest, len(blob))
    rooms, buildings, materials = (manifest[k] for k in ('rooms', 'buildings', 'materials'))
    if len(rooms) != len(set(rooms)) or set(rooms) != parents.keys():
        raise ValueError('pack room table does not equal the authored unique room set')
    room_building = {k: floor.rpartition('/')[0] for k, floor in parents.items()}
    if set(room_building.values()) - set(buildings):
        raise ValueError('room floor points outside the manifested building set')
    by_building = Counter(room_building.values())
    linked = defaultdict(set)
    lit_count = 0
    read = lambda descriptor: read_packed_section(blob, descriptor)
    palette = read(manifest['palette'])[0]
    for descriptor in [manifest['eager'], *manifest['chunks']]:
        meshes, _, _, instances = read(descriptor)
        visible_meshes = palette + meshes
        for row in instances:
            mesh, building, room = row[7:10]
            if room == NONE:
                continue
            if room >= len(rooms) or building >= len(buildings):
                raise ValueError('tagged window or component references an absent room or building')
            rid, bid = rooms[room], buildings[building]
            if room_building[rid] != bid:
                raise ValueError('mesh building differs from the tagged room parent building')
            if mesh >= len(visible_meshes):
                raise ValueError('tagged component references an absent mesh')
            if materials[visible_meshes[mesh][5]].get('emission') == 'room':
                linked[bid].add(rid)
                lit_count += 1
    if lit_ids is not None:
        lit_ids.update(room for rooms_here in linked.values() for room in rooms_here)
    return {
        'room_table': len(rooms),
        'rooms_with_lightable_glass': sum(map(len, linked.values())),
        'lightable_glass_instances_with_room': lit_count,
        'by_building': {b: {'authored_room_polygons': by_building[b],
                             'rooms_with_lightable_glass': len(linked[b])} for b in sorted(by_building)},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pack-dir', type=Path, required=True)
    p.add_argument('--layers', type=Path, default=ROOT / 'map' / 'layers')
    p.add_argument('--lit-rooms', type=Path, help='optional JSON list of public room IDs with tagged emissive glass')
    a = p.parse_args()
    features = json.loads((a.layers / 'rooms.geojson').read_bytes())['features']
    parents = {f['properties']['id']: f['properties']['parent'] for f in features}
    if len(parents) != len(features):
        raise ValueError('duplicate authored room ID')
    manifest, blob = load_pack(a.pack_dir)
    lit = set()
    result = coverage(manifest, blob, parents, lit_ids=lit)
    if a.lit_rooms:
        a.lit_rooms.write_text(json.dumps(sorted(lit), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

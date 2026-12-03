"""Offline QA of authored room/floor/window identities, with counts only. Never reads schedules."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from ..map.authored import ROOT
from .pack import NONE, PALETTE, read_section


def coverage(manifest, blob, parents):
    """Check both shared palette and section-local geometry; never infer an interior from a light."""
    rooms, buildings, materials = (manifest[k] for k in ('rooms', 'buildings', 'materials'))
    if len(rooms) != len(set(rooms)) or set(rooms) != parents.keys():
        raise ValueError('pack room table does not equal the authored unique room set')
    room_building = {k: floor.rpartition('/')[0] for k, floor in parents.items()}
    if set(room_building.values()) - set(buildings):
        raise ValueError('room floor points outside the manifested building set')
    by_building = Counter(room_building.values())
    linked = defaultdict(set)
    lit_count = 0
    palette = []
    for n, descriptor in enumerate([manifest['eager'], *manifest['chunks']]):
        start, size = descriptor['offset'], descriptor['length']
        meshes, _, _, instances = read_section(blob[start:start+size])
        if n == 0:
            palette = [m for m in meshes if m[6] & PALETTE]
        visible_meshes = palette + meshes if n else meshes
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
    a = p.parse_args()
    features = json.loads((a.layers / 'rooms.geojson').read_bytes())['features']
    parents = {f['properties']['id']: f['properties']['parent'] for f in features}
    if len(parents) != len(features):
        raise ValueError('duplicate authored room ID')
    manifest = json.loads((a.pack_dir / 'manifest.json').read_bytes())
    print(json.dumps(coverage(manifest, (a.pack_dir / 'twin.pack').read_bytes(), parents),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

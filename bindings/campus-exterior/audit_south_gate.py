"""Check the public gate dimensions, current terrain, mapped walking lines and frozen eave mark."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
from heapq import heappop, heappush
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from src.twin.ground import mapped_terrain
from twinview_compile.compare import measure, packed_silhouette, reference_masks
from twinview_compile.pack import COARSE, load_pack, read_packed_section


def read(path):
    return json.loads(path.read_bytes())


def dist(adj, a, targets):
    queue, seen = [(0., a)], set()
    while queue:
        d, i = heappop(queue)
        if i in seen:
            continue
        if i in targets:
            return d
        seen.add(i)
        for j, length in adj.get(i, []):
            if j not in seen:
                heappush(queue, (d+length, j))
    raise ValueError(f'No walking path from {a} to {targets}')


def audit(pack, network, png=None):
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    local = lambda g: project_local(g, origin)
    bid = '仙林/圆楼'
    forms = {f['properties']['id']: (local(shape(f['geometry'])), f['properties'])
             for f in read(ROOT/'map/layers/building_forms.geojson')['features']
             if f['properties']['building'] == bid}
    slab, sp = forms[f'form/{bid}/南门门廊板']
    shafts, _ = forms[f'form/{bid}/南门方柱']
    capitals, _ = forms[f'form/{bid}/南门柱头']
    manifest, blob = load_pack(pack)
    idx = manifest['buildings'].index(bid)
    coords = read_packed_section(blob, manifest['eager'])[3]
    zs = {float(row[2]) for row in coords if row[8] == idx and row[10] & COARSE}
    if len(zs) != 1:
        raise ValueError('Expected a shared building-local elevation in the production pack.')
    building_z, = zs
    west = '仙林/way/0536'
    ways = {f['properties']['id']: f for f in layers['ways'] if f['properties'].get('name') == '鼎新大道'}
    campus = local(shape(layers['campuses'][0]['geometry']))
    rules = read(ROOT/'twin/landscape/ground.json')
    terrain, _ = mapped_terrain(ROOT/'map', layers, local, campus.buffer(250),
                                water_styles=rules['lake_relief'],
                                datum_info=read(ROOT/'twin/landscape/vertical-datum.json'))
    lp = local(shape(ways[west]['geometry'])).intersection(slab)
    samples = [lp.interpolate(t, normalized=True) for t in np.linspace(0, 1, 131)]
    # This is overhead clearance above the modeled terrain along the centreline,
    # not as-built headroom or a survey measurement.
    clearance = [building_z+sp['base']-terrain.height(p.x,p.y) for p in samples]
    raw = network.read_bytes()
    graph = json.loads(raw)
    walk, edges = graph['flags']['walk'], defaultdict(list)
    on_west = defaultdict(list)
    shape_uv = local(shape(ways[west]['geometry'])).buffer(.06)
    for row in graph['edges']:
        a, b, length, flags = row[:4]
        if not flags & walk or graph['nodes'][a][2] != 0 or graph['nodes'][b][2] != 0:
            continue
        edges[a].append((b,length))
        edges[b].append((a,length))
    nodes = {tuple(p[:2]): i for i, p in enumerate(graph['nodes']) if p[2] == 0}
    west_ids = set()
    from shapely.geometry import Point
    # Clip candidate points in WGS84 before the metric test.
    extent = shape(ways[west]['geometry']).envelope.buffer(.000001)
    for lonlat, i in nodes.items():
        p = Point(*lonlat)
        if extent.covers(p) and shape_uv.covers(local(p)):
            west_ids.add(i)
    for i in west_ids:
        on_west[i] = [(b,l) for b,l in edges[i] if b in west_ids]
    north, south = [nodes[tuple(x)] for x in sorted(
        (ways[west]['geometry']['coordinates'][0],ways[west]['geometry']['coordinates'][-1]), key=lambda x:-x[1])]
    gnode, = graph['targets']['仙林/南门']
    sections = [dist(edges,gnode,{south}), dist(on_west,south,{north}), dist(edges,north,set(graph['targets']['仙林/图书馆']))]

    cam_path = ROOT/'bindings/cameras/BV1S3411H7VX-198.json'
    cam = read(cam_path)
    lock = read(ROOT/'bindings/terrain/frame-datum-lock.json')['cameras'][cam_path.stem]
    if sha256(cam_path.read_bytes()).hexdigest() != lock['camera_sha256']:
        raise ValueError('The registered camera does not match its vertical datum lock.')
    cam['position'][2] += lock['camera_z_shift_m']
    mask = packed_silhouette(cam, pack)
    if png:
        Image.fromarray(mask.astype(np.uint8)*255).save(png)
    return {
        'candidate_pack_sha256': sha256(blob).hexdigest(),
        'pack_bytes': len(blob), 'manifest_bytes': (pack/'manifest.json').stat().st_size,
        'compressed_eager_bytes': manifest['eager']['length'],
        'building_base_m_campus_datum': building_z,
        'slab_area_m2': slab.area,
        'shaft_areas_m2': [round(p.area,4) for p in shafts.geoms],
        'max_shaft_cap_center_offset_m': max(min(s.centroid.distance(c.centroid) for c in capitals.geoms) for s in shafts.geoms),
        'west_centreline_overhead_min_max_m': [min(clearance),max(clearance)],
        'centreline_to_shaft_face_m': {k: local(shape(f['geometry'])).intersection(slab).distance(shafts)
                for k,f in ways.items() if local(shape(f['geometry'])).intersects(slab)},
        'network_sha256': sha256(raw).hexdigest(),
        'walkable_m_south_gate_to_west_edge_then_library': sections,
        'rear_eave_window': measure(mask, *reference_masks(cam, 'south-gate-roof-edge')),
        'camera_z_conversion_m': lock['camera_z_shift_m'],
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pack', type=Path)
    parser.add_argument('network', type=Path)
    parser.add_argument('--mask', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.pack,args.network,args.mask), ensure_ascii=False, indent=2, allow_nan=False))

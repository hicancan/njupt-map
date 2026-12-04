"""Measure shipped Eager/Range bytes and exclusive raw physical payload, not FPS."""
import hashlib
import json
import sys
from pathlib import Path
from twinview_compile.pack import load_pack, read_packed_section


def measure(path):
    manifest, blob = load_pack(path)
    table, vertices, indices, instances = read_packed_section(blob, manifest['eager'])
    n_palette = manifest['palette']['count']
    physical = [i for i in instances if i[10] & 0x0004]
    p = {i[7]-n_palette for i in physical}
    v = {i[7]-n_palette for i in instances if not i[10] & 0x0004}
    if any(i < 0 or i >= len(table) for i in p):
        raise ValueError('physical-only mesh is not in this eager table')
    vb, ib = vertices.dtype.itemsize, indices.dtype.itemsize
    if (vb, ib) != (16, 4):
        raise ValueError('unexpected vertex/index wire layout')
    own = p - v
    return {'sha256': hashlib.sha256(blob).hexdigest(),
            'manifest_wire_bytes': (path/'manifest.json').stat().st_size,
            'pack_wire_bytes': len(blob), 'eager_wire_bytes': manifest['eager']['length'],
            'eager_raw_bytes': manifest['eager']['raw_length'], 'palette_wire_bytes': manifest['palette']['length'],
            'chunk_wire_bytes': sum(c['length'] for c in manifest['chunks']),
            'physical_contract': (manifest.get('ground_support') or {}).get('format'),
            'physical_instances': len(physical), 'physical_meshes': len(p), 'mesh_also_referenced_by_display': len(p & v),
            'physical_triangle_instances': sum(table[i[7]-n_palette][3]//3 for i in physical),
            'exclusive_raw_geometry_bytes': sum(table[i][1]*vb + table[i][3]*ib for i in own),
            'exclusive_raw_table_and_instance_bytes': 24*len(own)+32*len(physical),
            'note': 'Exclusive costs are uncompressed. The eager is deflated as a unit. Neither GPU draw time nor runtime heap is inferable from these bytes.'}


if __name__ == '__main__':
    print(json.dumps(measure(Path(sys.argv[1])),indent=2))

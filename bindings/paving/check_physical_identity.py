"""Compare two released-format fixtures with different visuals but the same walk surface.

Hash actual decoded world-space, winding-preserving triangles and their original
support-instance groups. Vertex/mesh reordering (or removing an unrelated draw)
should not alter this result. This test never constructs or repairs a walk surface.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from twinview_compile.pack import COARSE, NONE, load_pack, read_packed_section

if __package__:
    from .survey_contacts import PHYSICAL_CONTRACT, PHYSICAL_SUPPORT_ONLY
else:
    from survey_contacts import PHYSICAL_CONTRACT, PHYSICAL_SUPPORT_ONLY


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def ordered_face_hashes(triangles):
    # Start-corner choices are permutable, but a reversed winding, shifted point
    # or source seam change must not disappear. Normalize the two IEEE zero signs.
    triangles[triangles == 0.] = 0.
    for tri in triangles.astype('<f4', copy=False):
        a,b,c = (v.tobytes() for v in tri)
        yield min(a+b+c, b+c+a, c+a+b)


def inventory(pack):
    m, data = load_pack(pack)
    contract = m.get('ground_support') or {}
    if contract.get('format') != PHYSICAL_CONTRACT:
        raise ValueError('the explicit physical author contract is required on both packs')
    table, vertices, indices, instances = read_packed_section(data, m['eager'])
    n_palette = m['palette']['count']
    physical, groups, visuals = [], [], []
    for x,y,z,qx,qy,qz,qw,ref,building,room,flags,_ in instances:
        is_physical = bool(flags & PHYSICAL_SUPPORT_ONLY)
        if is_physical and (flags & COARSE or building != NONE or room != NONE):
            raise ValueError('unexpected non-ground support-only instance')
        if flags & COARSE or building != NONE or room != NONE:
            continue
        if ref < n_palette or (qx,qy,qz,qw) != (0,0,0,32767):
            raise ValueError('extend this audit for palette or rotated eager ground')
        start,n,first,count,step,mat_index,_ = table[ref-n_palette]
        material = m['materials'][mat_index]
        xyz = (vertices['p'][start:start+n].astype(np.float32)*np.float32(step)
               + np.array([x,y,z],dtype=np.float32))
        faces = list(ordered_face_hashes(xyz[indices[first:first+count].reshape(-1,3)]))
        group_digest = hashlib.sha256(b''.join(sorted(faces))).digest()
        if is_physical:
            if not faces:
                raise ValueError('zero-triangle explicit support instance')
            groups.append(group_digest); physical.extend(faces)
        else:
            # A recolour of a material used by an actual draw is also an A/B
            # change. Unused vocabulary entries are deliberately not counted.
            material_token = json.dumps(material,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
            visuals.append(hashlib.sha256(material_token+b'\0'+group_digest).digest())
    if not physical:
        raise ValueError('declared but missing physical triangle data')
    return {'pack_sha256': checksum(data), 'crs': m['crs'], 'origin_xy': m['origin_easting_northing'],
            'origin_lonlat': m.get('origin_lonlat'), 'vertical_datum': m.get('vertical_datum'),
            'explicit_contract': contract, 'physical_instance_count': len(groups),
            'physical_triangle_count': len(physical), 'visual_eager_ground_instance_count': len(visuals),
            'physical_triangles_sha256': checksum(b''.join(sorted(physical))),
            'physical_groups_sha256': checksum(b''.join(sorted(groups))),
            'visual_eager_ground_sha256': checksum(b''.join(sorted(visuals)))}


def compare(left, right):
    a,b = inventory(left),inventory(right)
    def match(*keys):
        return all(a[key] == b[key] for key in keys)
    checks = {'same_coordinate_contract': match('crs','origin_xy','origin_lonlat','vertical_datum'),
              'same_physical_contract': match('explicit_contract'),
              'same_physical_vertices_winding_and_triangles': match('physical_triangle_count','physical_triangles_sha256'),
              'same_support_group_membership': match('physical_instance_count','physical_groups_sha256'),
              'visible_ground_really_changed': not match('visual_eager_ground_sha256')}
    return {'before': a, 'after': b, 'checks': checks, 'pass': all(checks.values())}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('before',type=Path);p.add_argument('after',type=Path)
    a=p.parse_args();result=compare(a.before,a.after)
    print(json.dumps(result,indent=2,allow_nan=False));sys.exit(0 if result['pass'] else 1)

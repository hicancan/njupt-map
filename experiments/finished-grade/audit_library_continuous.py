"""Audit exact early ground, stepped comparison and continuous forecourt packs."""
import argparse
from functools import cache
import hashlib
import json
from pathlib import Path
import tempfile

from audit_library import CAMPUS, files
from src.world.format import MISSING, read_planes
from src.world.grade_mesh import substeps


def audit_dry_perimeter(meta, array, protected, wide, after, domain):
    """Read exact quarter boxes on both sides of every affected dry seam."""
    idx=lambda q:(q[1]-meta['z0'],q[0]-meta['x0'])
    def dry(q):
        j,i=idx(q)
        return (0 <= j < meta['h'] and 0 <= i < meta['w'] and q not in protected
                and not array['building'][j,i] and array['water'][j,i] == MISSING
                and meta['surfaces'][array['surf'][j,i]] in
                    {'grass','green','paving','path','asphalt','concrete'})

    def sample_map(value):
        return {(x,z):(y,value['nodes'][k]) for x,z,y,k in value['columns']}

    @cache
    def profile(q, case):
        cur = after_nodes if case else wide_nodes
        if q not in cur:
            return (int(array['ground'][idx(q)])*32+16,)*16
        y,v=cur[q]
        return tuple(y*32+a for a in substeps(v[5])) if len(v)==6 else (y*32+v[1]*4-16,)*16

    wide_nodes,after_nodes=map(sample_map,(wide,after))
    side=((-1,0,(0,4,8,12)),(1,0,(3,7,11,15)),(0,-1,(0,1,2,3)),(0,1,(12,13,14,15)))
    visited=set()
    checked, perimeter, worst_jump = 0,0,0
    for q in sorted(domain):
        assert dry(q),q
        for i,(dx,dz,samples) in enumerate(side):
            n=(q[0]+dx,q[1]+dz)
            edge=frozenset((q,n))
            if edge in visited or not dry(n):
                continue
            visited.add(edge)
            opposite=side[i^1][2]
            def jump(case):
                a,b=profile(q,case),profile(n,case)
                return max(abs(a[u]-b[v]) for u,v in zip(samples,opposite,strict=True))
            gap0,gap1=jump(False),jump(True)
            assert gap1<=max(gap0,12), (q,n,gap0/32,gap1/32)
            checked+=1
            if n not in domain:
                perimeter+=1
                worst_jump=max(gap1,worst_jump)
    return checked,perimeter,worst_jump/32


def report(wide, candidate, previous):
    a,b,c = map(files,(wide,candidate,previous))
    approved = {CAMPUS + name for name in ('facilities.json','finished.json','finished.lua')}
    updated = {k for k in a.keys() & b if a[k] != b[k]}
    assert not a.keys() - b.keys() and updated <= approved, updated
    meshes = b.keys() - a.keys()
    assert all(k.startswith(CAMPUS + 'models/campus_grade_') and k.endswith('.obj')
               for k in meshes)

    def load(data, n):
        return json.loads(data[CAMPUS+n])

    previous_grade, rejected_wide, after = [load(data,'finished.json') for data in (c,a,b)]
    by_cell = {(x,z):(y,k) for x,z,y,k in after['columns']}
    for x,z,y,k in previous_grade['columns']:
        assert by_cell[x,z] == (y,k)
        assert previous_grade['nodes'][k] == after['nodes'][k]
    for suffix in ('campus.bin','campus.json','entry_steps.json','vegetation.json','landmarks.json'):
        assert a[CAMPUS+suffix] == b[CAMPUS+suffix]

    def terrain_marks(data):
        f=load(data,'facilities.json')
        return {(x,z,name):y for places in f['tiles'].values() for x,y,z,k in places
                for name in [f['names'][k-1]]}

    old, new = map(terrain_marks,(a,b))
    assert new.keys() <= old.keys()
    assert all(old[k] == y for k,y in new.items())
    for x,z,k in old.keys()-new.keys():
        assert k.startswith('ink_') and k[-4:] == by_cell[x,z][1][-4:]

    @cache
    def model(name, rel):
        rows = b[CAMPUS+f'models/{name}.obj'].decode('ascii').splitlines()
        points = [tuple(map(float,s.split()[1:])) for s in rows if s.startswith('v ')]
        assert tuple(p[1] for p in points[:4]) == tuple(y/32 for y in rel)
        return sum(s.startswith('f ') for s in rows)

    mesh_cells, triangles, worst = 0,0,0.
    for _, k in by_cell.values():
        v = after['nodes'][k]
        if len(v) != 6:
            continue
        name, heights = v[4], tuple(v[5])
        mesh_cells += 1
        triangles += model(name,heights)
        sw,se,ne,nw = heights
        def physical(u,v):
            return sw+u*(se-sw)+v*(ne-se) if v<=u else sw+u*(ne-nw)+v*(nw-sw)
        physics = substeps(heights)
        for j in range(4):
            for i in range(4):
                for dx,dz in ((0,0),(1,0),(0,1),(1,1)):
                    plane = physical((i+dx)/4,(j+dz)/4)
                    worst=max(worst,abs(plane-physics[j*4+i])/32)
    assert worst <= .125
    base=load(b,'campus.json')
    clearance={(x,z) for x,z,*_ in load(b,'entry_steps.json')['clearance']}
    domain=by_cell.keys()-{(x,z) for x,z,*_ in previous_grade['columns']}
    with tempfile.TemporaryDirectory() as tmp:
        planes=Path(tmp)/'campus.bin'
        planes.write_bytes(b[CAMPUS+'campus.bin'])
        checks,perimeter,old_edge=audit_dry_perimeter(base,read_planes(planes,base['w'],base['h']),
                                                     clearance,rejected_wide,after,domain)
    return {
        'wide_pack_sha256': hashlib.sha256(wide.read_bytes()).hexdigest(),
        'continuous_pack_sha256': hashlib.sha256(candidate.read_bytes()).hexdigest(),
        'wide_pack_bytes': wide.stat().st_size,
        'continuous_pack_bytes': candidate.stat().st_size,
        'previous_caps_byte_equivalent': len(previous_grade['columns']),
        'newly_baked_unchanged_paint_masks': len(old)-len(new),
        'local_mesh_cells': mesh_cells,
        'stored_mesh_definitions': len(meshes),
        'local_mesh_triangles': triangles,
        'mesh_source_bytes': sum(len(b[k]) for k in meshes),
        'max_quarter_collision_error_m': worst,
        'affected_dry_edge_checks': checks,
        'dry_perimeter_checks': perimeter,
        'retained_worst_old_perimeter_edge_m': old_edge,
        'native_or_mobile_fps': 'not measured',
    }


if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('wide','candidate','previous'):
        cli.add_argument(name,type=Path)
    print(json.dumps(report(**vars(cli.parse_args())),indent=2))

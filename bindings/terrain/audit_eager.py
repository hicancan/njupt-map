"""Measure marginals by repacking the same eager section with selected terrain triangles.

No test pack is published; each variant remaps its own mesh indices. DEFLATE
is non-additive so the order and the reference byte count are reported.
"""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import zlib
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.twin import __main__ as site
from twinview_compile import compiler,regional_terrain
from twinview_compile.pack import Section,encode


def run():
    meshes={};stats={}
    context=regional_terrain.context_meshes
    mesh_from=compiler.mesh_from
    def tagged(terrain,*args,**kwargs):
        core=terrain.region.core.bounds
        for corner,part in context(terrain,*args,**kwargs):
            part.terrain_audit_origin=corner;part.terrain_audit_core=core
            yield corner,part
    def record(part,*args,**kwargs):
        m=mesh_from(part,*args,**kwargs)
        if hasattr(part,'terrain_audit_origin'):
            corner=part.terrain_audit_origin;left,bottom,right,top=part.terrain_audit_core
            points=(m.positions.reshape(-1,3,3).mean(axis=1)+np.asarray(corner))[:,:2]
            inner=(points[:,0]>=left)&(points[:,0]<=right)&(points[:,1]>=bottom)&(points[:,1]<=top)
            tags=np.where(inner,'regional_inner','regional_outer')
            meshes[id(m)]=(tags,part.material)
        return m
    def inspect(output,manifest,palette,eager,chunks):
        def byte_count(sec):
            raw=encode(sec); enc=zlib.compressobj(9,zlib.DEFLATED,-15)
            return {'raw_bytes':len(raw),'wire_bytes':len(enc.compress(raw)+enc.flush()),
                    'triangles':sum(len(m.positions)//3 for m in sec.meshes)}
        n=len(palette.meshes)
        def selection(allowed):
            sec=Section();index={}
            for ix,m in enumerate(eager.meshes):
                if id(m) in meshes:
                    group,_=meshes[id(m)];keep=np.isin(group,allowed)
                    if not keep.any(): continue
                    if not keep.all():
                        cut=np.repeat(keep,3)
                        m=replace(m,positions=m.positions[cut],normals=m.normals[cut],uvs=m.uvs[cut],ao=m.ao[cut])
                index[n+ix]=n+len(sec.meshes);sec.meshes.append(m)
            for instance in eager.instances:
                if instance.mesh<n:sec.instances.append(instance)
                elif instance.mesh in index: sec.instances.append(replace(instance,mesh=index[instance.mesh]))
            return byte_count(sec)
        stats['same_scene_eager_no_regional_fill']=selection([])
        stats['plus_inner_hills_and_known_water']=selection(['regional_inner'])
        stats['plus_outer_visible_lod']=selection(['regional_inner','regional_outer'])
        stats['full_original_section']=byte_count(eager)
        assert stats['plus_outer_visible_lod']==stats['full_original_section']
        # Allow compiler's normal reporting to run on the real build, not an
        # invented result. write() is unchanged in producing the inspected pack.
        return orig_write(output,manifest,palette,eager,chunks)
    orig_write=compiler.write
    try:
        regional_terrain.context_meshes=tagged;compiler.mesh_from=record;compiler.write=inspect
        with tempfile.TemporaryDirectory() as dst:
            argv=sys.argv;sys.argv=['compile','--out',dst]
            try:
                from contextlib import redirect_stdout
                with redirect_stdout(sys.stderr): site.main()
            finally:sys.argv=argv
            d=json.loads((Path(dst)/'manifest.json').read_bytes())['eager']
            stats['original_first_range']=d
            assert stats['full_original_section']['wire_bytes']==d['length']
    finally:
        regional_terrain.context_meshes=context;compiler.mesh_from=mesh_from;compiler.write=orig_write
    return stats

if __name__=='__main__':
    print(json.dumps(run(),indent=2))

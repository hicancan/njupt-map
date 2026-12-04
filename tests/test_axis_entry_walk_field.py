"""The west-step acceptance probe cannot certify a decorated visual fallback."""
import importlib.util
from pathlib import Path

import pytest
from shapely.geometry import box

from twinview_compile.mesh import Part, flat
from twinview_compile.pack import Instance, Section, load_pack, mesh_from, write


def probe():
    path=Path(__file__).resolve().parents[1]/'bindings/terrain/axis-entries/check_walk_field.py'
    spec=importlib.util.spec_from_file_location('axis_entry_walk_check',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_visible_slab_never_proves_contact_or_seals_a_physical_void(tmp_path):
    mod=probe();eager=Section()
    def add(area,z,flags):
        part=Part('test');flat(part,area,z)
        eager.instances.append(Instance(len(eager.meshes),0.,0.,0.,flags=flags))
        eager.meshes.append(mesh_from(part,0))
    hole=box(1.0,1.0,2.0,2.0)
    add(box(0.,0.,4.,4.),2.2,0)  # visible paint even across a true hole
    add(box(0.,0.,4.,4.).difference(hole),2.,mod.SUPPORT)
    manifest={'materials':[{'id':'stone'}],'rooms':[],'buildings':[],
              'ground_support':{'format':'heightfield-walk/1'}}
    write(tmp_path,manifest,Section(),eager,[])
    manifest,pack=load_pack(tmp_path)
    tris=mod.physical_triangles(manifest,pack,((0,0),(4,4)))
    assert list(mod.columns(tris,1.5,1.5))==[]
    assert len(mod.columns(tris,3.3,2.0)) and max(mod.columns(tris,3.3,2.0))==pytest.approx(2.,abs=.0002)
    del manifest['ground_support']
    with pytest.raises(ValueError,match='not a substitute'):
        mod.physical_triangles(manifest,pack,((0,0),(4,4)))

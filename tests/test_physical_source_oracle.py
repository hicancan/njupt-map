"""Only signed physical triangles count. A painted patch over a gap is not a floor."""
import importlib.util
from pathlib import Path
import pytest
from shapely.geometry import box
from twinview_compile.mesh import Part,flat
from twinview_compile.pack import Section,Instance,mesh_from,write

module=Path(__file__).resolve().parents[1]/'bindings/terrain/physical_source_oracle.py'
s=importlib.util.spec_from_file_location('grade_oracle',module);oracle=importlib.util.module_from_spec(s);s.loader.exec_module(oracle)

def test_only_signed_geometry_in_local_vertical_datum(tmp_path):
    grade=Part('base');flat(grade,box(0,0,1,1),1.25)
    decoration=Part('base');flat(decoration,box(0,0,4,4),3.5)
    signed=mesh_from(grade,0)
    signed.position_step_m=1/128
    visible=mesh_from(decoration,0)
    section=Section(meshes=[signed,visible],instances=[Instance(0,0,0,0,flags=4),Instance(1,0,0,0)])
    m={'materials':[{'id':'base','base_color':'#777777','metallic':0,'roughness':1,'pattern':{'kind':'flat'}}],
       'buildings':[],'rooms':[],'crs':'EPSG:32650','origin_lonlat':[0.,0.],'origin_easting_northing':[10.,20.],'vertical_datum':{'origin_m':33.5},'ground_support':{'format':'heightfield-walk/1'}}
    src={'normalized_xyz_um_sha256':'fixture','origin_easting_northing':[10.,20.],'local_zero_egm2008_m':33.5,'probes':[
      {'xy_m':[.503,.373],'z_m':1.25,'has_ordinary_support':True,'source':'s','role':'grade'},
      {'xy_m':[1.503,1.373],'has_ordinary_support':False,'source':'s','role':'gap'}]}
    write(tmp_path,m,Section(),section,[])
    r=oracle.compare(src,tmp_path)
    assert r['signed_pages_triangles']==2 and not r['failures'] and r['max_abs_m']<.001
    src['probes'][0]['z_m']=3.5
    assert len(oracle.compare(src,tmp_path)['failures'])==1
    del m['ground_support']
    with pytest.raises(ValueError, match='physical support'):
        write(tmp_path,m,Section(),section,[])
    legacy=Section(meshes=[visible],instances=[Instance(0,0,0,0)])
    write(tmp_path,m,Section(),legacy,[])
    with pytest.raises(ValueError,match='absent physical contract'):oracle.compare(src,tmp_path)

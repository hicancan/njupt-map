"""Shared west library aperture keeps source transforms and texture coordinates."""
import numpy as np
import pytest

from src.map.authored import ROOT,load_layers,origin_of
from src.world.curtain import authored_window,textured_triangles,trim


def test_plane_clip_interpolates_uv_instead_of_stretching_panels():
    tri=np.array([[1.,0.,0.,0.,0.],[1.,2.,0.,2.,0.],[1.,0.,2.,0.,2.]])
    clipped=np.array(trim(tri,1,.5,1))
    assert clipped.shape == (3,5)
    assert np.allclose(clipped[:,1:3],clipped[:,3:])
    assert sorted(clipped[:,1]) == [.5,.5,2.]
    assert sorted(clipped[:,2]) == [0.,0.,1.5]
    assert trim(tri,1,3.,1) == []


def test_shared_library_grid_uses_the_crown_and_protects_canopy_cap():
    origin=origin_of(load_layers(ROOT,names=("campuses",)))
    glass,crown,highest,cap,placements=authored_window(ROOT,origin)
    assert crown[0]<65<glass[0]<68<crown[2]
    assert glass[1]<-207<-181<glass[3]
    assert cap == pytest.approx(10.2)
    assert highest == pytest.approx(22.1)
    assert len(placements) == 126
    section=(-207.5,-180.5,-4.5,6.5)
    tris = list(textured_triangles(placements,-15.5,section))
    assert len(tris) == 2768
    for mat,xyz,uv in tris:
        assert mat in {"alu-grey","glass-blue"} and len(xyz)==len(uv)==3
        assert xyz[:,1].min()>=section[0]-1e-8 and xyz[:,1].max()<=section[1]+1e-8
        assert xyz[:,2].min()>=section[2]-1e-8 and xyz[:,2].max()<=section[3]+1e-8
        if mat=="glass-blue":
            assert np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0])[0] < 0 # west-facing exterior

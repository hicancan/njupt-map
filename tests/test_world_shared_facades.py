"""Test the shared aperture's geometry projected into an exposed voxel face."""
import numpy as np
import pytest
from shapely.geometry import box

from src.world.facades import Opening, facet_triangles, projected_ink, projected_parts, subtract_neighbour


def test_bay_ink_uses_literal_compiler_surfaces_and_does_not_spill_to_neighbours():
    params = {"w_m": 2., "h_m": 1.5, "mullions": [4, 2], "frame_m": .08, "reveal_m": .1}
    shape = projected_parts({"generator": "window"}, params)
    assert shape["glass"].bounds == pytest.approx((-1., .08, 1., 1.42))
    assert shape["frame"].bounds == pytest.approx((-1.08, 0., 1.08, 1.5))
    # There are eight open cells in the frame, not one blanket dark rectangle.
    assert len(shape["frame"].interiors) == 8
    opening = Opening(np.array([0., 0.]), np.array([1., 0.]), np.array([0., 1.]),
                      1.08, (0, 3), shape)
    patch, ink = projected_ink(opening, np.array([-.5, .50]), np.array([1., 0.]),
                               np.array([0., 1.]), (-1, 2))
    assert patch.equals(box(0, 0, 1, 2))
    assert ink["glass"].bounds == pytest.approx((0., .08, 1., 1.42))
    assert projected_ink(opening, np.array([-.5, .75]), np.array([1., 0.]),
                         np.array([0., 1.]), (-1, 2)) is None
    assert projected_ink(opening, np.array([-.5, .50]), np.array([1., 0.]),
                         np.array([0., -1.]), (-1, 2)) is None


def test_glass_never_propagates_behind_another_level_and_faces_out():
    assert subtract_neighbour(0, 8, (2, 6)) == [(0, 2), (6, 8)]
    assert subtract_neighbour(0, 8, (-1, 9)) == []
    assert subtract_neighbour(0, 8, None) == [(0, 8)]
    n, t = np.array([1., 0.]), np.array([0., 1.])
    verts = facet_triangles(box(0, 2, 1, 3), np.array([99., 100.]), t, n)
    assert verts.shape == (6, 3)
    assert verts[:, 0] == pytest.approx(np.full(6, 99.007))
    assert verts[:, 1].min() == 100 and verts[:, 1].max() == 101
    assert verts[:, 2].min() == 2 and verts[:, 2].max() == 3
    tris = verts.reshape(-1, 3, 3)
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    assert (normals[:, 0] > 0).all()

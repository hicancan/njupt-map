"""Analytical cross-section must not mistake a true hole or a step for a seam."""
import numpy as np
from shapely import STRtree
from shapely.geometry import Polygon

from bindings.paving.survey_contacts import Faces


def surface(patches):
    mesh = Faces.__new__(Faces)
    mesh.tris, mesh.refs, polys = [], [], []
    for left, right, height, mat in patches:
        quad = [(left,-1,height), (right,-1,height), (right,1,height), (left,1,height)]
        for idx in ([0,1,3],[1,2,3]):
            a, b, c = tri = np.asarray([quad[i] for i in idx], dtype=float)
            ab, ac = b-a, c-a
            mesh.tris.append((a, ab, ac, ab[0]*ac[1]-ab[1]*ac[0]))
            mesh.refs.append({'material': mat, 'triangle': len(mesh.refs)})
            polys.append(Polygon(tri[:, :2]))
    mesh.index = STRtree(polys)
    return mesh


def sampling(*patches):
    return surface(patches).strip(np.array([0.,0.]), np.array([1.,0.]), .08)


def test_shared_edge_and_flat_overlap_have_no_abrupt_step_or_unbacked_ground():
    for margin in [0., .001]:
        gap, step, slope, _, holes = sampling((-.2, margin, 3, 'field'), (-margin, .2, 3, 'joint'))
        assert max(gap, step, slope) < 1.e-12 and not holes


def test_submillimetre_real_void_reports_both_encoded_face_references():
    gap, step, _, _, holes = sampling((-.2, -.00025, 3, 'field'), (.00025, .2, 3, 'joint'))
    assert abs(gap-.0005) < 1.e-12 and step == 0
    assert len(holes) == 1
    h = holes[0]
    assert abs(h['width_mm']-.5) < 1.e-9
    assert [h[k]['material'] for k in ('negative_normal_side', 'positive_normal_side')] == ['field', 'joint']
    np.testing.assert_allclose(h['edges_xy_m'], [[-.00025,0.],[.00025,0.]],atol=1.e-12)


def test_visible_continuous_xy_does_not_hide_a_vertical_step():
    gap, step, _, where, _ = sampling((-.2, 0., 3., 'field'), (0., .2, 3.03, 'joint'))
    assert gap == 0 and abs(step-.03) < 1.e-12
    assert where['materials'] == ['field', 'joint']

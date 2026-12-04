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


def test_shore_gap_reports_original_bank_separately_from_snapped_domain():
    from shapely.geometry import box
    from bindings.paving.locate_shore_gap import against
    edges = [[.00035, 0.], [.0029, 0.]]
    wet = against(edges, box(-1., -1., 0., 1.))
    dry = against(edges, box(.00235, -1., 1., 1.))
    assert wet['edge_covered'] == [False, False]
    np.testing.assert_allclose([wet['covered_mm'], wet['not_covered_mm']], [0., 2.55])
    assert dry['edge_covered'] == [False, True]
    np.testing.assert_allclose([dry['covered_mm'], dry['not_covered_mm']], [.55, 2.])


def _fixture(path, *, show=True, visual_lift=.03, physical_lift=0., declare=True, physical=True):
    from twinview_compile.mesh import Part, flat
    from twinview_compile.pack import Instance, Section, mesh_from, write
    from bindings.paving.survey_contacts import PHYSICAL_CONTRACT, PHYSICAL_SUPPORT_ONLY
    from shapely.geometry import box
    m = {'crs': 'EPSG:32650', 'origin_easting_northing': [681692.108,3554893.117],
         'materials': [{'id':'field','pattern':{'kind':'stone'}},
                       {'id':'joint','pattern':{'kind':'stone'}}]}
    if declare:
        m['ground_support'] = {'format': PHYSICAL_CONTRACT}
    groups = [(0,physical_lift,PHYSICAL_SUPPORT_ONLY)] if physical else []
    if show:
        groups += [(1,visual_lift,0)]
    eager = Section()
    for mat,z,flags in groups:
        part = Part('surface');flat(part,box(-2,-2,2,2),z)
        eager.instances.append(Instance(len(eager.meshes),0,0,0,flags=flags))
        eager.meshes.append(mesh_from(part,mat))
    write(path,m,Section(),eager,[])
    return path


def test_explicit_survey_does_not_switch_to_a_raised_visual_or_make_up_a_surface(tmp_path):
    import pytest
    from shapely.geometry import box
    crop = box(-1,-1,1,1)
    source = _fixture(tmp_path/'source')
    visual = Faces(source,crop,'visual')
    physical = Faces(source,crop,'physical')
    column=lambda a:max(t[2]+.08*t[3] for t in a.spans(np.array([-.08,0.]),np.array([1.,0.]),.16)
                        if t[0]<=.08<=t[1])
    assert abs(column(visual)-.03)<.0001 and abs(column(physical))<1.e-6
    assert {r['material'] for r in visual.refs} == {'joint'}
    assert {r['material'] for r in physical.refs} == {'physical-support'}
    old = _fixture(tmp_path/'old', declare=False, physical=False)
    with pytest.raises(ValueError, match='cannot substitute display'):
        Faces(old,crop,'physical')
    with pytest.raises(ValueError, match='requires eager faces'):
        _fixture(tmp_path/'unbacked', physical=False)
    # A corrupted/external declaration is still rejected by the reader.
    import json
    manifest_file = old/'manifest.json'
    manifest = json.loads(manifest_file.read_bytes())
    manifest['ground_support'] = {'format': 'heightfield-walk/1'}
    manifest_file.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='zero support-only'):
        Faces(old,crop,'physical')


def test_visual_ablation_preserves_real_support_and_mutated_physics_is_detected(tmp_path):
    from bindings.paving.check_physical_identity import compare
    source=_fixture(tmp_path/'source')
    disappeared=_fixture(tmp_path/'off',show=False)
    higher_paint=_fixture(tmp_path/'higher-paint',visual_lift=.06)
    risen_ground=_fixture(tmp_path/'higher-ground',show=False,physical_lift=.015)
    assert compare(source,disappeared)['pass']
    assert compare(source,higher_paint)['pass']
    import json
    recoloured = _fixture(tmp_path/'recoloured')
    material_file = recoloured/'manifest.json'
    manifest = json.loads(material_file.read_bytes())
    manifest['materials'][1]['base_color'] = '#e2d4c0'
    material_file.write_text(json.dumps(manifest))
    assert compare(source,recoloured)['pass']
    differs=compare(source,risen_ground)
    assert not differs['pass'] and not differs['checks']['same_physical_vertices_winding_and_triangles']
    assert not compare(source,source)['checks']['visible_ground_really_changed']

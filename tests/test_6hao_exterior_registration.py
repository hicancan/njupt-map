"""The exterior comparison is reproducible and never fits a declared check point."""
import importlib.util
from pathlib import Path
import numpy as np

F=Path(__file__).resolve().parents[1]/"bindings/6hao"/"exterior_registration.py"
S=importlib.util.spec_from_file_location("six_exterior_registration", F)
M=importlib.util.module_from_spec(S)
S.loader.exec_module(M)


def test_exterior_withheld_observations_not_fitted_or_used_to_move_doors():
    result=M.evaluate()
    assert result["model_edge_tolerance_m"] == .25
    values=list(result["views"].values())
    np.testing.assert_allclose([v["end_faces_affine"]["held_out_street"]["rms_m"] for v in values],
                               [1.3720,2.2061],atol=.002)
    for v in values:
        assert all(not run["meets_model_edge_tolerance"] for run in v.values())
        assert all(len(run["held_out_all"]["each_m"])==3 for run in v.values())
        assert v["end_faces_projective"]["training"]["maximum_m"] < .0001
        assert v["end_faces_projective"]["held_out_all"]["maximum_m"] > 1
        assert v["with_courtyard_affine"]["held_out_all"]["maximum_m"] > 1


def test_projective_and_affine_synthetic_control_predict_fifth_unseen_point():
    src=np.array([[0,0],[0,3],[4,3],[4,0],[1.2,2.2]])
    dst=src@np.array([[.4,.7],[-.2,.9]])+[15,9]
    for kind in ("affine","projective"):
        np.testing.assert_allclose(M.fit_xy(src,dst,[0,1,2,3],kind),dst,atol=1e-8)


def test_proper_similarity_flips_raster_y_once_and_does_not_fit_holdouts():
    # A non-axis-aligned reflected image coordinate system; the real map should
    # retain turn order, lengths in a single scale and right angles.
    pixels = np.asarray([[2,2], [7,2], [7,6], [2,6], [3.5,9]], dtype=float)
    angle = np.radians(31.5)
    rotation = np.array([[np.cos(angle),np.sin(angle)],[-np.sin(angle),np.cos(angle)]])
    expected = (pixels * [1.,-1.]) @ rotation * .164 + [24.,-7.]
    scale, deg, offset, project = M.pixel_similarity(pixels[:4], expected[:4])
    np.testing.assert_allclose([scale,deg], [.164,31.5], atol=1e-10)
    np.testing.assert_allclose(offset, [24.,-7.], atol=1e-10)
    np.testing.assert_allclose(project(pixels), expected, atol=1e-10)


def test_similarity_rejects_coincident_or_invalid_controls():
    import pytest
    a = np.asarray([[1.,1.],[2.,2.]])
    for src, dst in [(a[:1],a[:1]),(np.zeros((2,2)),a),
                     (a,np.zeros((2,2))), (a,[[1,2],[3,np.nan]])]:
        with pytest.raises(ValueError):
            M.pixel_similarity(src, dst)


def test_two_real_plan_views_retain_independent_corners_and_use_one_scale():
    fitted = [view["end_faces_similarity"] for view in M.evaluate()["views"].values()]
    np.testing.assert_allclose([v["scale_m_per_normalized_px"] for v in fitted],
                               [.16416786, .16581544], atol=1e-7)
    np.testing.assert_allclose([v["held_out_all"]["rms_m"] for v in fitted],
                               [2.1657, 1.9892], atol=.0002)
    assert all(len(v["held_out_all"]["each_m"]) == 3 for v in fitted)

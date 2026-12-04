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

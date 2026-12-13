from copy import deepcopy

import pytest

from library_approach import WEST_ENTRY, west_start


def court():
    # Synthetic paved approach; only the first two vertices of row 0 define
    # the toe. Their midpoint is on the axis of the 36-step west flight.
    return {
        "positions_enu": [50.958972033, -179.280085398, -15.5,
                          50.958972033, -207.662708977, -15.5,
                          31., -207.662708977, -14.5, 31., -179.280085398, -14.5,
                          50.958972033, -179.280085398, -15.355,
                          50.958972033, -207.662708977, -15.355],
        "riser_paint": {"entry_id": WEST_ENTRY, "rows": [[0, 1, 4, 5]]},
        "groups": [{"id": "paving-grey", "support": True, "ground_triangles": 2,
                    "indices": [0, 3, 1, 1, 3, 2]}],
    }


def test_west_axis_uses_real_pedestrian_path_without_moving_support():
    data = court()
    original = deepcopy(data)
    args = west_start(data, lambda *a: a)
    assert args == pytest.approx((35.975146, -193.471397, 1., 0.), abs=1e-6)
    assert data == original


def test_west_axis_fails_closed_if_flight_or_paving_is_missing():
    data = court()
    data["groups"][0]["ground_triangles"] = 1  # rest is decorative, not support
    with pytest.raises(ValueError, match="forecourt"):
        west_start(data, None)
    del data["riser_paint"]
    with pytest.raises(ValueError, match="flight"):
        west_start(data, None)

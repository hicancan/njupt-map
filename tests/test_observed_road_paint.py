import json
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from bindings.panoramas.register_gate_road import registration
from src.map.authored import ROOT
from src.map.road_markings import observed_crossings

def test_measured_stations_with_reversed_negative_world_coords():
    line={"anchor":"p","ends_m":[[0.,-1.],[-3.,-5.]],"fraction":[0.,.25,1.],"span_m":4., "paint_m":.45}
    shapes=list(observed_crossings({"crossings":[line]}, {"p":Point(2.,1.)}))
    assert len(shapes)==3
    assert [p.area for p in shapes] == pytest.approx([1.8]*3)
    np.testing.assert_allclose([p.centroid.coords[0] for p in shapes],[[2,0],[1.25,-1],[-1,-4]],atol=1e-10)
    assert not shapes[0].intersects(shapes[1])
    for bad in ([0.,.5,.5,1.],[.5,1.],[0.,float("nan"),1.]):
        with pytest.raises(ValueError):
            list(observed_crossings({"crossings":[dict(line,fraction=bad)]},{"p":Point(2.,1.)}))

def test_outside_ground_control_groups():
    obs=json.loads((ROOT/'bindings/panoramas/gate-road-controls.json').read_bytes())
    assert set(obs['fit']).isdisjoint(obs['holdout'])
    res=registration(ROOT,obs)
    assert res['fit']['count']==8 and res['holdout']['count']==8
    assert res['holdout']['max_m']<2.5 # map consistency, not geodetic or camera accuracy


def test_report_keeps_measured_grade_and_integer_transport_separate():
    from bindings.panoramas.profile_gate_grade import profile
    report=profile()
    assert report["outside_convex_hull"] == 0
    assert report["distinct_cells"] > 80
    lo,hi=report["continuous_range_m"]
    assert lo < -16.5 < hi and hi-lo < .5
    assert report["max_adjacent_continuous_delta_m"] < .02
    assert any(j["delta_v1_m"]==1 and abs(j["delta_continuous_m"])<.02 for j in report["rounding_jumps"])

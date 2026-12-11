import json
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from bindings.panoramas.register_gate_road import registration
from src.map.authored import ROOT
from src.world.facilities import observed_crossings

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

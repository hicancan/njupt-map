"""A close exterior drawing symbol is not an access decision."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
F=Path(__file__).resolve().parents[1]/"bindings/6hao"
spec=importlib.util.spec_from_file_location("six_aprons",F/"entrance_candidates.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def test_nearest_reports_independent_candidates_and_a_margin_without_forcing_bijection():
    v=m.nearest([[0,0],[.5,0],[10,0]],[[0,1],[9,0],[15,0]])
    assert [x["first"] for x in v]==[0,0,1]
    assert v[0]["d1_m"]==1 and v[0]["d2_minus_d1_m"]==8
    assert m.nearest([[0,0]],[[1,0],[-1,0]])[0]["d2_minus_d1_m"]==0
    with pytest.raises(ValueError):m.nearest([[0,0]],[[1,0]])


def test_private_samples_do_not_ship_and_uncertain_symbols_never_become_doors():
    r=json.loads((F/"entrance-candidate-report.json").read_bytes())
    assert r["mapped_entrances"]==len(r["entrances"])==8
    assert len(r["provenance"]["sha256"])==64
    assert not (F/r["provenance"]["observation_file"]).exists()
    assert r["positively_identified_public_thresholds"]==0
    for row in r["entrances"].values():
        assert row["verified_visitor_threshold"] is None
        assert row["distance_to_verified_threshold_m"] is None
        assert len(row["views"])==2
        for v in row["views"].values():
            assert v["d2_m"] >= v["d1_m"] > .25
            assert abs(v["d2_minus_d1_m"]-(v["d2_m"]-v["d1_m"])) <= .011

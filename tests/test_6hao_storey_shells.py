from collections import Counter
from importlib import import_module
from pathlib import Path

import numpy as np
import pytest

m=import_module("bindings.6hao.storey_shells")
read=m.m.read


def test_real_ten_source_comparison_and_two_never_fitted_street_checks():
    r=read(m.HERE/"storey-shell-audit.json")
    src={v["file"]:v["floor"] for v in read(m.HERE/"source-inventory.json")["source"]}
    assert {k:v["storey"] for k,v in r["views"].items()}==src
    assert r["fit_controls"]==4 and r["withheld_checks_per_view"]==2
    for floor,summary in r["storeys"].items():
        a=[v for v in r["views"].values() if v["storey"]==int(floor)]
        d=[e for v in a for e in v["held_out_street"]["each_m"]]
        assert len(d)==summary["withheld_street_checks"]==2*len(a)
        assert abs(np.sqrt(np.mean(np.square(d)))-summary["rms_against_shell_m"])<=.001
        assert abs(max(d)-summary["max_against_shell_m"])<=.001
        assert all(v["metres_per_frame_px"]>0 for v in a)
    assert r["physical_access_verified"] is False and r["floor_links_inferred_from_overlay"] is False
    assert sum(v["withheld_street_checks"] for v in r["storeys"].values())==20
    assert not (m.HERE/r["upper_receipt"]["filename"]).exists()


def test_incomplete_receipt_and_invalid_corner_convention_are_rejected(tmp_path):
    import json
    p=tmp_path/"case.json"
    for order,why in [(m.ORDER,"ten source"),([0,1,4,5,3,2],"convention")]:
        p.write_text(json.dumps({"schema":"schematic-storey-exterior-clicks/1",
                                 "ring_landmarks":order,"sources":[]}))
        with pytest.raises(ValueError,match=why):
            m.audit(p)


def test_visible_denominators_are_not_invented_room_ids_or_graph_arrivals():
    r=read(m.HERE/"door-label-coverage.json")["storeys"]
    src=read(m.HERE/"source-inventory.json")["source"]
    assert {int(k):v["source_views"] for k,v in r.items()}==dict(Counter(i["floor"] for i in src))
    for floor in "1234":
        assert r[floor]["complete_numbering_visible"] is False
        assert r[floor]["numbered_threshold_coverage"] is None
    row=r["5"]
    lo,hi=row["requested_label_interval_inclusive"]
    assert row["number_of_distinct_legible_labels_in_interval"]==hi-lo+1==22
    assert row["number_of_independent_rooms_in_interval"] is None
    assert row["exterior_to_numbered_thresholds_accepted"]==0

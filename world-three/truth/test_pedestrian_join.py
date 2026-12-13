"""Do not infer a new walkway from overlapping or intersecting map lines."""
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from audit_pedestrian_join import GateScene, graph, report, shortest, clip_on_edge


def test_crossing_lines_and_near_start_do_not_add_a_strict_node():
    lines = [
        ("a","pedestrian",[(0.,0.),(2.,0.)]),
        ("b","pedestrian",[(1.,-1.),(1.,1.)]),
    ]
    base = graph(lines)
    assert shortest(base,(0.,0.),(1.,1.)) is None
    assert shortest(base,(.2,.005),(2.,0.)) is None
    distance,i,p = clip_on_edge(lines[0][2],(.2,.005))
    assert distance == pytest.approx(.005)
    assert shortest(graph(lines,("a",i,p)),p,(2.,0.))["length_m"] == pytest.approx(1.8)
    assert shortest(graph(lines,("a",i,p)),p,(1.,1.)) is None


def test_actual_court_does_not_acquire_a_separate_footway():
    if not os.getenv("GATE_PACK"):
        pytest.skip("set the frozen ground input")
    qa = report(GateScene(Path(os.environ["GATE_PACK"])))
    assert not qa["strict_start_is_vertex"] and qa["strict_finish_is_vertex"]
    assert qa["strict_exact_route"] is None
    assert {kind for _,kind in qa["exact_start_incident_ways"]} == {"service","entrance"}
    diag = qa["diagnosis"]
    assert diag["projection_m"] == pytest.approx(.004053481)
    assert diag["route"]["way_ids"][0] == "仙林/way/070"
    assert diag["route"]["length_m"] == pytest.approx(201.358305)
    assert abs(diag["eastward_070_within_service_surface_m"]-diag["eastward_070_m"]) < .001

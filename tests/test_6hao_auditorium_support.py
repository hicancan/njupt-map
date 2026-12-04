"""Model support and 2-D foyer registration are separate, reproducible checks."""
import json
from importlib import import_module
m = import_module("bindings.6hao.auditorium_support")


def test_shared_terrain_reproduces_unpassable_model_step_without_moving_entry():
    a = m.audit()
    published = json.loads((m.HERE/"auditorium-support-audit.json").read_bytes())
    for k, v in a.items():
        assert published[k] == v
    assert a["number_of_registry_entries"]==8
    assert a["level"] == 1 and a["registered_entry"].endswith("/entrance/02")
    assert a["footprint_seat_m"] < a["ground_at_registered_entry_m"] < a["footprint_high_m"]
    assert abs(a["ground_minus_indoor_m"] - .430833)<1e-5
    assert 0 <= a["registered_point_to_shell_rim_m"] < .01
    assert not a["same_datum_at_grade"] and not a["measured_on_site"]


def test_two_views_discriminate_inboard_threshold_from_shell_misfit():
    d=json.loads((m.HERE/"auditorium-support-audit.json").read_bytes())
    assert d["published_route"] is False
    assert len(d["private_receipt"]["sha256"])==64
    assert not (m.HERE/d["private_receipt"]["filename"]).exists()
    assert len(d["schematic_views"])==2
    for v in d["schematic_views"].values():
        assert v["nearest_registered_to_outer_threshold"]==d["registered_entry"]
        assert 1.4 < v["outer_to_registered_m"] < 1.8
        margins=v["shell_margin_at_mark_m"]
        assert 5.5 < margins["inboard_hall_jamb_midpoint"] < 5.7
        assert margins["end_hall_jamb_midpoint"] < -1
    assert d["separation_between_fitted_views_m"]["inboard_hall_jamb_midpoint"]<.2

"""Gate depth is in the upper returns. Never move a ground contact or the lettering."""
from copy import deepcopy
from math import isclose

import pytest
from shapely.affinity import translate
from shapely.geometry import Point, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.gateway_scene import portal_specs
from src.map.portal_wings import wing_frame, wing_frames


@pytest.fixture(scope="module")
def gate():
    spec, = portal_specs(ROOT).values()
    layers = load_layers(ROOT, names=("campuses", "building_forms"))
    origin = origin_of(layers)
    local = lambda g: project_local(g, origin)
    names = (spec["shafts"], spec["canopy"], spec["wings"]["upper_plate"],
             spec["wings"]["adjacent_roof"])
    forms = {p["id"]: (local(shape(f["geometry"])), p)
             for f in layers["building_forms"] if (p := f["properties"])["id"] in names}
    return spec, layers, local, tuple(forms[k] for k in names)


@pytest.mark.parametrize("quantized", [False, True])
def test_every_short_post_has_two_contacts_and_only_the_game_needs_a_missing_plate(gate, quantized):
    spec, layers, local, (_, lower, east, teaching) = gate
    result, = wing_frames(ROOT, layers, local, quantized=quantized)
    west, bottom, top = result.bodies[0]
    h = round if quantized else float
    assert (bottom, top) == (h(east[1]["base"]), h(east[1]["top"]))
    assert not west.intersects(Point(57, -720))
    assert isclose(west.area, 500, abs_tol=2)
    if quantized:
        restored, lo, hi = result.bodies[1]
        assert restored.equals(lower[0].intersection(east[0]))
        assert (lo, hi) == (13, 14)
        assert 166 < restored.area < 169
    posts = result.bodies[1 + int(quantized):]
    assert len(posts) == 10
    assert sum(west.covers(foot) for foot, _, _ in posts) == 6
    assert sum(east[0].covers(foot) for foot, _, _ in posts) == 4
    for foot, start, stop in posts:
        assert stop == bottom
        assert any(base.covers(foot) and start == h(props["top"])
                   for base, props in (lower, teaching))
    assert min(lo for _, lo, _ in result.bodies) >= 13
    assert result.owner == spec["owner"]
    assert sum(len(p.positions) for p in result.parts.values()) // 3 < 2000
    assert all(len(p.positions) == len(p.uvs) for p in result.parts.values())


def test_unseated_wing_or_widened_column_set_is_not_exportable(gate):
    spec, _, _, forms = gate
    moved = (translate(forms[-1][0], xoff=-100), forms[-1][1])
    with pytest.raises(ValueError, match="lacks its roof or base"):
        wing_frame(spec, *forms[:-1], moved)
    widened = deepcopy(spec)
    widened["wings"]["west_over_plate_m"] = 16
    with pytest.raises(ValueError, match="open central span"):
        wing_frame(widened, *forms)

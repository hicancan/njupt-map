"""A stair is a physical path over a mapped apron, never a colour on grass."""

from dataclasses import replace

import pytest
from shapely.geometry import Point, box

from src.map.entry_steps import EntrySteps
from src.world.entry_steps import step_tops


def flight():
    return EntrySteps(
        "south",
        Point(91.788, -249.339),
        box(88, -261, 99, -248),
        180,
        6,
        4,
        1,
        2,
        1,
        0.125,
        "stone",
        "edge",
        4.5,
    )


def ground(p):
    return (-16 if p[1] == -249 else -15) * 8 + 4


def wall(p):
    return p[1] >= -248 or p[1] == -249 and p[0] < 88


def test_treads_and_infill_preserve_the_existing_high_shoulder():
    changed = step_tops(flight(), ground, wall, lambda p: not wall(p))
    assert len(changed) == 35
    for x in range(89, 95):
        assert changed[x, -253] == -115  # 12.5 cm first tread
        for z in range(-252, -248):
            assert changed[x, z] == -114  # including the one-metre lip depression
    assert [changed[x, -249] for x in (96, 97, 98)] == [-116, -118, -121]
    assert (98, -250) not in changed
    assert all(h > ground(p) for p, h in changed.items())


def test_overlapping_flights_unpaved_hosts_and_unsafe_grade_fail_closed():
    with pytest.raises(ValueError, match="invalid dry host"):
        step_tops(flight(), ground, wall, lambda p: p != (92, -252))
    with pytest.raises(ValueError, match="uneven stair toe"):
        step_tops(flight(), lambda p: ground(p) + (p == (91, -254)), wall, lambda p: True)
    with pytest.raises(ValueError, match="outside declared"):
        step_tops(flight(), lambda p: ground(p) - (p == (91, -249)), wall, lambda p: True)
    with pytest.raises(ValueError, match="eighth"):
        step_tops(replace(flight(), rise_m=0.15), ground, wall, lambda p: True)


def test_entry_steps_follow_outward_bearing_not_an_axis_aligned_bounding_box():
    s = replace(flight(), door=Point(0, 0), bearing_deg=225, width_m=2)
    assert s.height(-2.5, -2.5) == 0.125
    assert s.height(-2, -2) == 0.25
    assert s.height(-2, 2) == 0
    assert s.height(1, 1) == 0


def test_cut_stone_nosings_cover_each_eighth_exactly_once():
    from src.world.entry_steps import cut_tread

    assert cut_tread(flight(), (91, -253), 1) is None  # unchanged cardinal apron
    step = replace(flight(), door=Point(0, 0), bearing_deg=225, width_m=7, depth_m=5.9,
                   rises=4, run_m=1, rise_m=.125, back_m=0)
    partial = 0
    for x in range(-7, 1):
        for z in range(-7, 1):
            cap = round(8 * step.height(x + .5, z + .5))
            boxes = cut_tread(step, (x, z), cap) if cap else None
            if not boxes:
                continue
            partial += 1
            for i in range(8):
                for j in range(8):
                    u, v = (i+.5)/8, (j+.5)/8
                    height, = [e+.5 for a,b,c,d,e,f in boxes if a <= u-.5 < d and c <= v-.5 < f]
                    assert height == max(.125, step.height(x+u, z+v))
    assert partial > 10

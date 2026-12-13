"""M1: keep the observed notch separate from unverified entrances and views."""
import json
import os
from pathlib import Path

import pytest

from south_gate import GateScene, build
from teach2_south import TEACH2, _gallery_pairs, build_teach2


@pytest.fixture(scope="module")
def pack():
    if not os.getenv("GATE_PACK") or not os.getenv("GATE_PROFILE"):
        pytest.skip("set the Gate fixtures")
    return Path(os.environ["GATE_PACK"])


def test_teach2_only_observed_recess_has_windows(pack):
    scene = GateScene(pack)
    author = build_teach2(scene)
    assert author["entrances"] == "unplaced"
    assert author["storeys_m"] == [0,3.8,7.4,11.,14.6,18.2,21.9]
    assert author["notch"]["levels"] == [4,5,6]
    assert author["notch"]["bays_per_level"] == 10
    assert author["notch"]["gallery_bays"] == 6
    groups = author["groups"]
    assert len(groups) == 6
    assert author["materials"]["proxy-floor-band"]["metallic"] == 0.0
    for key in ("176","177","178"):
        assert any(row["material"] == "proxy-floor-band" for row in groups[f"form/{TEACH2}/{key}"])
    assert {k for k,v in groups.items() if any(m["material"].startswith("glass") for m in v)} == {
        f"form/{TEACH2}/178"}
    for key, rows in groups.items():
        src = scene.lookup("building_forms",key)
        assert author["form_ranges_m"][key.rsplit("/",1)[1]] == (
            src["properties"]["base"],src["properties"]["top"])
        assert max(p[2] for row in rows for p in row["positions"]) == pytest.approx(
            scene.seat(TEACH2)+src["properties"]["top"])
    centre = scene.polygon(scene.lookup("building_forms",f"form/{TEACH2}/178"))
    for row in groups[f"form/{TEACH2}/178"]:
        if row["material"].startswith("glass"):
            from shapely.geometry import Point
            assert all(centre.contains(Point(e,n)) for e,n,z in row["positions"])


def test_stage_replaces_teach2_proxy_without_mutating_ground_route_or_gate(pack,tmp_path):
    common = dict(round_hall=True,plaza_paving=True,teach1_south=True,west_booth=True,teach1_west=True)
    profile = Path(os.environ["GATE_PROFILE"])
    before, after = tmp_path/"before",tmp_path/"after"
    build(pack,profile,before,**common)
    build(pack,profile,after,teach2_south=True,**common)
    for key in ("camera.json","teach2-camera.json","west-camera.json","collision.json","author.json",
                "west-route.json","round-hall.json","teach1-south.json"):
        assert (before/key).read_bytes() == (after/key).read_bytes()
    b,a = (json.loads((p/"context.json").read_bytes()) for p in (before,after))
    assert set(b["proxies"])-set(a["proxies"]) == {TEACH2}
    for key in ("ground_triangles","trees","tree_exclusions","paving_finishes"):
        assert b[key] == a[key]
    def ground(data):
        pts = data["positions_enu"]
        return {g["id"]:[pts[3*i:3*i+3] for i in g["indices"][:3*g["ground_triangles"]]]
                for g in data["groups"] if g["ground_triangles"]}
    assert ground(b) == ground(a)


def test_gallery_pairs_have_wider_separators_and_narrower_central_pair():
    pairs = _gallery_pairs(40, .9, {"group_span_fractions": [.35,.30,.35],
                                    "inner_post_m": .44, "group_post_m": .90})
    gaps = [left-right for (_,right),(left,_) in zip(pairs,pairs[1:])]
    assert gaps == pytest.approx([.44,.90,.44,.90,.44])
    widths = [r-l for l,r in pairs]
    assert widths[0] == pytest.approx(widths[1])
    assert widths[:2] == pytest.approx(widths[-2:])
    assert widths[2] == pytest.approx(widths[3])
    assert widths[2] < widths[1]


def test_teaching_wings_respect_registered_extent_and_approach(pack):
    from shapely.geometry import Point

    scene = GateScene(pack)
    before = build_teach2(scene)
    after = build_teach2(scene, teaching_wings=True)
    for key in ("seat_m", "storeys_m", "form_ranges_m", "notch", "entrances"):
        assert before[key] == after[key]
    for key in ("178", "179", "180", "181"):
        part = f"form/{TEACH2}/{key}"
        assert before["groups"][part] == after["groups"][part]

    for key in ("176", "177"):
        part = f"form/{TEACH2}/{key}"
        shell = scene.polygon(scene.lookup("building_forms", part)).buffer(.00001)
        rows = after["groups"][part]
        assert after["wings"][key]["classroom_bays"] > 0
        assert any(m["material"] == "glass-blue" for m in rows)
        for row in rows:
            for x, y, z in row["positions"]:
                h = z - after["seat_m"]
                assert -.00001 <= h <= 18.20001
                if not shell.covers(Point(x, y)):
                    # No approach obstructions or panes floating off the wall.
                    assert key == "177" and not row["material"].startswith("glass")
                    assert 3.09999 <= h <= 3.40001
    east = after["wings"]["177"]
    assert set(east["stair_bays"]) == {f"{TEACH2}/1/楼梯9", f"{TEACH2}/1/楼梯10"}
    assert east["canopy"]["entrance"] == f"{TEACH2}/entrance/04"
    assert east["canopy"]["offset_m"] < 1.5
    assert east["canopy"]["overhang_m"] == 2.6
    assert east["end_screens"] == 1
    screen, = [m for m in after["groups"][f"form/{TEACH2}/177"] if m["material"] == "paint-navy"]
    assert len(screen["positions"]) == 5*3*3*6
    assert after["wing_basis"]["east-piers-and-square-recesses"]["status"] == "有证据"
    for part in ("wing-bays", "east-stair-slots", "entry-04"):
        assert after["wing_basis"][part]["status"] == "推断"


def test_teaching_wings_reject_unregistered_canopy(pack):
    scene = GateScene(pack)
    door = scene.lookup("entrances", f"{TEACH2}/entrance/04")
    door["geometry"] = scene.lookup("entrances", f"{TEACH2}/entrance/01")["geometry"]
    with pytest.raises(ValueError, match="one entrance"):
        build_teach2(scene, teaching_wings=True)

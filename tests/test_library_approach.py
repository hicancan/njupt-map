"""The approach must use the existing bays, not cover either mapped door."""
from pathlib import Path
import json

import pytest

from src.map.entry_porticos import dimensions


ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_bytes())


def test_south_wings_follow_library_casements_and_stop_above_both_doors():
    spec = read("twin/buildings/图书馆.json")
    porch = read("twin/landscape/porticos/library-south.json")
    profile, = spec["facades"]
    sash, = profile["floors"]["all"]["A"]
    glass = read("twin/vocabulary/components.json")[sash["c"]]["materials"]["glass"]
    low, = [r for r in spec["world_facade"] if "form/仙林/图书馆/46" in r["forms"]]
    assert low["forms"] == ["form/仙林/图书馆/46"]
    assert low["glass"] == glass and low["pier"] == low["band"] == spec["wall"]
    assert low["bay_m"] == round(profile["bay_m"])
    assert low["bay_m"] - low["pier_m"] == pytest.approx(sash["w_m"])

    wing, = [g for g in porch["groups"] if g["role"] == "南翼长窗、横梃与外挑窗台"]
    canopy, = [g for g in porch["groups"] if g["role"] == "平挑檐、檐下矩肋和青灰压边"]
    head = max(box[5] for m in canopy["members"] for box in dimensions(m))
    windows = []
    for member in wing["members"]:
        for r0, d0, h0, r1, d1, h1 in dimensions(member):
            assert h0 > head and d1 <= .36  # no apron/threshold or low opening changes
            assert r1 <= 6.62 or r0 >= 18.98  # no overlap with the central glazed seam
            if member["material"] == glass:
                assert member["repeat"][1] == profile["bay_m"]
                assert (r1 - r0, h1 - h0) == pytest.approx((sash["w_m"], sash["h_m"]))
                windows.append((r0, h0))
    assert len(set(windows)) == 21  # 3 + 4 bays on each of the three storeys

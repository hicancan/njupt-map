"""The dated west-front observation narrows the façade rule, not the map."""
import json
import math
from collections import Counter
from pathlib import Path

from shapely.geometry import shape
from twinview_compile import building

from src.map.authored import load_layers, origin_of, project_local

ROOT = Path(__file__).resolve().parents[1]


def test_south_canteen_west_fins_and_two_glazed_rows_do_not_restyle_other_elevations():
    records = load_layers(ROOT, names=("campuses", "buildings", "building_forms"))
    origin = origin_of(records)
    ident = "仙林/一食堂"
    record, = [f["properties"] for f in records["buildings"] if f["properties"]["id"] == ident]
    forms = {}
    for f in records["building_forms"]:
        p = f["properties"]
        if p["building"] == ident:
            g = project_local(shape(f["geometry"]), origin)
            forms[p["id"]] = [(q, p["base"], p["top"]) for q in getattr(g, "geoms", (g,))]
    masses = [part for form in forms.values() for part in form]
    vocabulary = {"components": json.loads((ROOT / "twin/vocabulary/components.json").read_bytes())}
    design = json.loads((ROOT / "twin/buildings/一食堂.json").read_bytes())
    # Existing undifferentiated recipe as matched control: the authored west rule
    # is prepended, not substituted for the original all-facing recipe.
    before = {**design, "facades": design["facades"][1:]}
    old, observed = [building.build(d, record, masses, {}, [], vocabulary, forms) for d in (before, design)]
    face = lambda p: building.facing(-math.sin(p.yaw), math.cos(p.yaw))
    same_outside_west = lambda b: [p for p in b.placements if face(p) != "W"]
    assert same_outside_west(observed) == same_outside_west(old)
    assert old.unique.keys() == observed.unique.keys()
    for key in observed.unique:
        assert old.unique[key].positions == observed.unique[key].positions

    windows = [p for p in observed.placements if p.component == "window-casement" and face(p) == "W"]
    reg = [p for p in windows if p.params["w_m"] == 2.8]
    assert sorted(Counter(round(p.z, 2) for p in reg).items()) == [(0.8, 14), (4.87, 14)]
    assert sum(p.z > 8 for p in windows) == 3  # short returns retain the published recipe
    assert all(5 * p.params["w_m"] < 3 * 5.4 for p in reg)  # narrowed aperture in each approx. bay
    fins = [p for p in observed.placements if p.component == "pier" and p.params["depth_m"] == .74]
    assert len(fins) == 16  # 9+5 bays over the two mapped long runs, including ends
    assert all(face(p) == "W" and p.z == 0 and p.params["h_m"] > 12 for p in fins)

from collections import defaultdict
import json
import math

import pytest

from src.map.authored import ROOT
from src.world.build import build
from src.world.exterior_steps import boxes_for_strip


def test_nodebox_clips_both_sides_of_fractional_tile_boundaries():
    strip = (0.28, -.25, .78, .25)
    assert list(boxes_for_strip(strip, -.13, -.65, 0, 0)) == [
        (-1, (.28, .35, -.25, .5, .5, .25)),
        (0, (.28, -.5, -.25, .5, -.13, .25)),
    ]
    assert list(boxes_for_strip(strip, -.13, -.65, 1, 0))[-1] == (
        0, (-.5, -.5, -.25, -.22, -.13, .25),
    )


def test_shared_source_steps_keep_all_walk_surfaces_and_legacy_places(tmp_path):
    build(ROOT, tmp_path, None, exterior_steps=True)
    mod = tmp_path/"mods/campus"
    recipe = json.loads((mod/"entry_steps.json").read_bytes())
    (source,) = recipe["sources"].values()
    assert source["count"] == source["painted_risers"] == 36
    assert source["top_m"]-source["base_m"] == pytest.approx(5.22)
    toe = source["toe"][0]-.5
    z = source["toe"][1]-.5
    bands = defaultdict(list)
    for dx, dy, dz, key in recipe["solids"]:
        if abs(z-dz) <= .5:
            bands[dx].extend((dx+a, dz+b, dy+c, dx+d, dz+e) for a, _, b, d, c, e in recipe["boxes"][key-1])
    for step in range(source["count"]):
        x = toe+(step+.5)*source["run_m"]
        heights = [top for x0,z0,top,x1,z1 in bands[math.floor(x+.5)] if x0 <= x <= x1 and z0 <= z <= z1]
        assert max(heights) == pytest.approx(source["base_m"]+(step+1)*source["rise_m"], abs=1e-5)
    # The columns still identify the original campus buildings for consumers.
    h = json.loads((mod/"campus.json").read_bytes())
    assert h["version"] == 1 and "仙林/图书馆" in h["building_ids"]

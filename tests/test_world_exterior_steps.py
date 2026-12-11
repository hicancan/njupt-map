from collections import defaultdict
import json
import math

import numpy as np
import pytest
from twinview_compile import building, components

from src.map.authored import ROOT
from src.world.build import build
from src.world.exterior_steps import boxes_for_strip, curtain_panels, write_textured_obj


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


def test_placed_curtain_wall_keeps_shared_triangles_uvs_and_materials(tmp_path):
    parts = json.loads((ROOT/"twin/vocabulary/components.json").read_bytes())
    spec = parts["curtain-wall"]
    made = building.Built("fixture")
    place = building.Placement("curtain-wall", {"w_m":1.49,"h_m":2.12,"grid_m":[1.49,2.12]},
                               2.25, 3.29, 4.32, math.pi/2)
    made.placements = [place]
    got = list(curtain_panels(made, parts))
    direct = components.GENERATORS[spec["generator"]](building.quantize({**spec["defaults"],**place.params}))
    for (mat, xyz, uv), (slot, part) in zip(got, direct.items(), strict=True):
        assert mat == spec["materials"][slot]
        np.testing.assert_array_equal(uv, part.uvs)
        u,v,w = np.array(part.positions).T
        np.testing.assert_allclose(xyz, np.column_stack((place.x-v,place.y+u,place.z+w)))
        path = tmp_path/f"{slot}.obj"
        write_textured_obj(path, [(xyz,uv)], [8,9,10])
        rows = path.read_text().splitlines()
        assert sum(r.startswith("f ") for r in rows) == len(xyz)//3
        np.testing.assert_allclose([list(map(float,r.split()[1:])) for r in rows if r.startswith("vt ")], uv)

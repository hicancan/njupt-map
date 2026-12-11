"""An authored tree location is not a random green cell; geometry is deterministic and dry."""
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import shape
import zstandard

from src.map.authored import project_local
from src.world.columns import compile_columns
from src.world.format import ARRAYS
from src.world.vegetation import crown_spans

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def planted_world(tmp_path_factory):
    out = tmp_path_factory.mktemp("planted-campus")
    header = compile_columns(ROOT, out)
    trees = json.loads((out/"vegetation.json").read_bytes())
    raw = zstandard.ZstdDecompressor().decompress((out/"campus.bin").read_bytes())
    arrays, off = [], 0
    for _, _, dtype in ARRAYS:
        a = np.frombuffer(raw, dtype, header["h"]*header["w"], off).reshape(header["h"],header["w"])
        arrays.append(a); off += a.nbytes
    return header, trees, arrays


def test_rule_sources_and_authored_tree_identity(planted_world):
    h,v,_ = planted_world
    source = json.loads((ROOT/"twin/landscape/trees.geojson").read_bytes())["features"]
    auth = {r[-1]:r for r in v["anchors"] if r[4] == "authored"}
    assert len(auth) == len(source)
    assert sum(k.startswith("仙林/教学区东侧/树位/") for k in auth) == 252
    for feature in source:
        key = feature["properties"]["id"]
        point = project_local(shape(feature["geometry"]), h["origin_easting_northing"])
        x,_,z,t,*_ = auth[key]
        assert (x,z) == (math.floor(point.x),math.floor(point.y))
        assert v["templates"][t-1]["component"] == "tree-" + feature["properties"]["species"]
    assert set(v["kept"]) >= {"authored","courtyard","forecourt","green","residence-yard","road","shore","woodland"}
    assert set(p["component"] for p in v["templates"]) == {
        "tree-camphor", "tree-ginkgo", "tree-ginkgo-autumn", "tree-willow"}
    assert Counter(v["kept"]) + Counter(r[2] for r in v["held"]) == Counter(v["candidates"])


def test_every_root_is_dry_clear_and_above_support(planted_world):
    h,v,(ground,water,surf,building,*_) = planted_world
    cells = set()
    for x,g,z,t,_,_ in v["anchors"]:
        i, j = x-h["x0"], z-h["z0"]
        assert (x,z) not in cells and 0 <= i < h["w"] and 0 <= j < h["h"]
        cells.add((x,z))
        assert g == ground[j,i] and water[j,i] == -32768 and building[j,i] == 0
        assert h["surfaces"][surf[j,i]] in ("green","grass")
        assert 0 < t <= len(v["templates"])


def test_species_profiles_are_original_distinct_and_bounded():
    shapes = []
    for form in ("round","conical","weeping"):
        spans = crown_spans(form,9,6,1)
        assert spans == crown_spans(form,9,6,1)
        voxels = [(dx,y,dz,slot) for dx,dz,b,e,slot in spans for y in range(b,e+1)]
        assert len({v[:3] for v in voxels}) == len(voxels)
        assert (0,1,0,1) in voxels and (0,9,0,2) in voxels
        assert all(1 <= y <= 9 for _,y,_,_ in voxels)
        shapes.append(frozenset(voxels))
    assert len(set(shapes)) == 3
    with pytest.raises(ValueError):
        crown_spans("unrecognized",9,6,1)

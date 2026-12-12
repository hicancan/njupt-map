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
from src.world.format import ARRAYS, SURFACES
from src.world.tools.audit_trees import audit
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


def test_north_lake_walk_has_a_sunlit_entry_and_high_canopy(planted_world):
    """Test the compiled spans independently of the Luanti node readback."""
    h, v, (ground, water, surface, building, *_) = planted_world
    trees = [row for row in v["anchors"] if row[5].startswith("仙林/中博湖北/树位/")]
    assert len(trees) == 22
    paths = h["surfaces"].index("path")
    shade = set()
    for x, y, z, k, rule, _ in trees:
        assert rule == "authored"
        crown = v["templates"][k-1]
        if crown["reach"] < 5:
            continue
        for dx, dz, bottom, top, slot in crown["spans"]:
            xx, zz = x+dx, z+dz
            i, j = xx-h["x0"], zz-h["z0"]
            if surface[j, i] != paths:
                continue
            assert slot == 2 and not building[j, i] and water[j, i] == -32768
            floor = int(ground[j, i])
            if y+top >= floor+6:
                # These actual trees naturally clear the path, not just by Lua clipping.
                assert y+bottom >= floor+6
                shade.add((xx, zz))
    assert all(100 <= x <= 205 and -605 <= z <= -553 for x, z in shade)
    assert sum(x < 136 for x, _ in shade) >= 60
    assert sum(x >= 165 for x, _ in shade) >= 200


@pytest.mark.parametrize(("slot", "height"), [(1, 6), (2, 5)])
def test_native_probe_rejects_path_trunks_and_low_leaves(tmp_path, slot, height):
    """Inject a solid trunk or a leaf only four metres above a dry path."""
    h = {"x0": 0, "z0": 0, "w": 1, "h": 1, "surfaces": SURFACES}
    (tmp_path/"campus.json").write_text(json.dumps(h))
    values = (0, -32768, SURFACES.index("path"), 0, 0, 0, 0)
    raw = b"".join(np.array([v], dt).tobytes() for v, (_, _, dt) in zip(values, ARRAYS))
    (tmp_path/"campus.bin").write_bytes(zstandard.ZstdCompressor().compress(raw))
    (tmp_path/"vegetation.json").write_text('{"anchors":[]}')
    point = {"x": 0, "y": height, "z": 0}
    (tmp_path/"vegetation-roi.json").write_text(json.dumps({"lo": point, "hi": point}))
    (tmp_path/"vegetation-nodes.raw").write_bytes(bytes([slot]))
    with pytest.raises(ValueError, match="path trunk or canopy"):
        audit(tmp_path, tmp_path, tmp_path/"result")


def test_park_exit_has_a_clear_path_and_a_separate_crosswise_footway(planted_world):
    """Use release walk coordinates, not the surface polygon as its own oracle."""
    from shapely.geometry import LineString, Point, box

    h, v, (ground, water, surface, building, *_) = planted_world
    path = LineString([(167.205, -511.376), (178.103, -516.915),
                       (185.700, -518.931), (198.139, -516.712)])
    footway = LineString([(191.05, -507.5), (194.225, -517.93),
                          (195.50, -522.05), (199.10, -533.0)])
    assert path.crosses(footway)
    # The park track keeps its own finish through the junction, up to the
    # asphalt. Tree roots must not force a step off either walking line.
    for line, radius, allowed in ((path, 1.5, {"concrete", "asphalt"}),
                                  (footway, 1.2, {"paving", "concrete"})):
        seen, heights = set(), set()
        for x in range(165, 203):
            for z in range(-536, -504):
                if line.distance(Point(x, z)) <= radius:
                    j, i = z-h["z0"], x-h["x0"]
                    assert not building[j, i] and water[j, i] == -32768
                    seen.add(h["surfaces"][surface[j, i]])
                    heights.add(int(ground[j, i]))
        assert seen == allowed and len(heights) == 1

    trees = [row for row in v["anchors"] if row[5].startswith("仙林/公园东口/树位/")]
    assert len(trees) == 5
    for x, _, z, _, rule, _ in trees:
        stem = box(x-.5, z-.5, x+.5, z+.5)
        assert rule == "authored"
        assert path.distance(stem) > 3.5 and footway.distance(stem) > 1.5


def test_east_exit_across_the_road_retains_dry_paved_strip_and_curved_hedge(planted_world):
    h, vegetation, (_, water, surface, building, *_) = planted_world
    hedge = [a for a in vegetation["anchors"] if "/公园东口/弧边绿篱/" in a[-1]]
    assert len(hedge) == 29
    edge = [(x, z) for x, _, z, _, _, _ in hedge]
    assert edge[0] == (205, -529) and edge[-1] == (233, -525)
    assert all(x1 == x0 + 1 and 0 <= z1 - z0 <= 1
               for (x0, z0), (x1, z1) in zip(edge, edge[1:]))
    for x, _, z, index, _, _ in hedge:
        assert vegetation["templates"][index - 1]["spans"] == [[0, 0, 1, 1, 2]]
        # At each station, the strip passes between the foliage and the carriageway,
        # with no planting or building interference.
        assert any(h["surfaces"][surface[z + step - h["z0"], x - h["x0"]]] == "paving"
                   for step in (1, 2))

    def walkable(x, z):
        j, i = z - h["z0"], x - h["x0"]
        return (not building[j, i] and water[j, i] == -32768
                and h["surfaces"][surface[j, i]] == "paving")

    pending, seen = [(205, -527)], set()
    while pending:
        x, z = pending.pop()
        if not (203 <= x <= 241 and -528 <= z <= -523):
            continue
        if (x, z) in seen or not walkable(x, z):
            continue
        seen.add((x, z))
        pending.extend(((x+1, z), (x-1, z), (x, z+1), (x, z-1)))
    assert (233, -524) in seen and (241, -524) in seen

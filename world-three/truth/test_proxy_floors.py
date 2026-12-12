"""Keep placeholder styling separate from measured or fully authored elevations."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from shapely import union_all
from shapely.geometry import Polygon, box, mapping, shape

from context import FLOOR_BAND, Mesh, floor_band_centres, proxies


@pytest.mark.parametrize("levels", [None, 0, 1, "6", 2.5, True])
def test_do_not_invent_internal_lines(levels):
    props = {} if levels is None else {"levels": levels}
    assert floor_band_centres(props, -15, 9) == ()


def test_proxy_wall_bands_partition_only_the_original_above_grade_wall():
    def feature(key, x, floors=None):
        props = {"id": "fixture/" + key, "height_m": 18}
        if floors is not None:
            props["levels"] = floors
        return {"geometry": mapping(box(x, 0, x+1, 2)), "properties": props}

    scene = SimpleNamespace(
        layers={"buildings": [feature("no-legacy-recipe", 0, 6),
                              feature("one", 2, 1), feature("unknown", 4),
                              feature("full-author", 6, 6), feature("out-of-tile", 20, 6)]},
        polygon=lambda row: shape(row["geometry"]),
        hosts={"loaded-model": "fixture/full-author"},
        seat=lambda key: 2,
        grade=lambda e, n: 0,
    )
    mesh = Mesh()
    assert proxies(scene, box(-1, -1, 10, 10), mesh) == [
        "fixture/no-legacy-recipe", "fixture/one", "fixture/unknown"
    ]
    vertices = list(mesh.positions)
    bands = [vertices[i] for i in mesh.groups[FLOOR_BAND]]
    assert len(bands) == 4 * 5 * 6
    assert {x for x, _, _ in bands} == {0, 1}
    assert {z for _, _, z in bands} == {c + d for c in (5, 8, 11, 14, 17) for d in (-.09, .09)}
    # The east wall's original rectangle remains covered exactly once.
    pieces = []
    for material in ("concrete-light", FLOOR_BAND):
        ids = mesh.groups[material]
        for i in range(0, len(ids), 3):
            triangle = [vertices[j] for j in ids[i:i+3]]
            if all(x == 1 for x, _, _ in triangle):
                pieces.append(Polygon([(y, z) for _, y, z in triangle]))
    goal = box(0, -1, 2, 20)
    assert union_all(pieces).equals(goal)
    assert sum(p.area for p in pieces) == pytest.approx(goal.area)
    assert len(mesh.groups["roof-membrane"]) == 3 * 2 * 3


@pytest.mark.skipif(not os.getenv("GATE_PACK"), reason="set pinned world pack")
def test_every_campus_footprint_without_a_full_author_compiles():
    from compile import Scene

    scene = Scene(Path(os.environ["GATE_PACK"]))
    footprints = [f for f in scene.layers["buildings"] if f.get("geometry")]
    domain = box(*union_all([scene.polygon(f) for f in footprints]).bounds)
    expected = {f["properties"]["id"] for f in footprints} - set(scene.hosts.values())
    mesh = Mesh()
    assert set(proxies(scene, domain, mesh)) == expected
    assert set(mesh.groups) <= scene.materials.keys()

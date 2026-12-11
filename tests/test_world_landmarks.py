"""Independent round-trip and placement checks for the optional visual/collision data."""
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest
from shapely.geometry import shape

from src.map.authored import load_layers, origin_of, project_local
from src.world.columns import LAYERS
from src.world.landmarks import building_subjects, landscape_subjects, write_obj
from src.world.tools.landmark_sheet import emitted


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def source():
    layers = load_layers(ROOT, names=LAYERS)
    def local(g):
        return project_local(g, origin)
    origin = origin_of(layers)
    vocab = {k: json.loads((ROOT/f"twin/vocabulary/{k}.json").read_bytes())
             for k in ("materials", "components")}
    return layers, local, vocab


def test_all_authored_outlines_are_attached_once(source):
    subjects = list(building_subjects(ROOT, *source))
    attached = [s.name.removeprefix("glyph/") for s in subjects if s.name.startswith("glyph/")]
    expected = [p.stem for p in (ROOT/"twin/vocabulary/glyphs").glob("*.json")]
    assert sorted(attached) == sorted(expected)
    for gate in (s for s in subjects if s.name.startswith("colonnade/")):
        # A complete overhead slab without legs still passes a top-down comparison.
        # The native side view must include the mapped shafts underneath that slab.
        shafts = [poly for poly, low, high in gate.supports if low == 0 and high > 2]
        assert shafts
        xyz = np.concatenate([a for _, a in gate.surfaces])
        assert xyz[:,2].min() == 0
    for s in subjects:
        if not s.name.startswith("glyph/"):
            continue
        spec = json.loads((ROOT/f"twin/vocabulary/glyphs/{s.name[6:]}.json").read_bytes())
        (mat, xyz), = s.surfaces
        assert mat == spec["material"]
        assert np.ptp(xyz[:,2]) == pytest.approx(spec["height_m"], abs=.0001)
        # The extruded front area equals the source outline minus its counters.
        from shapely.geometry import Polygon
        area = sum(Polygon(p["outer"], p["holes"]).area
                   for glyph in spec["glyphs"] for p in glyph["polygons"])*spec["height_m"]**2
        p = xyz.reshape(-1,3,3)
        v = np.cross(p[:,1]-p[:,0], p[:,2]-p[:,0])/2
        normal = v[0]/np.linalg.norm(v[0])
        assert np.maximum(0, v @ normal).sum() == pytest.approx(area, abs=.0001)


def test_obj_orientation_survives_luanti_x_flip(tmp_path):
    pos = [-5, 3, 10]
    src = np.array([[1.25, 2, 4.1], [0, 1.5, 2.5], [-1, 1, 0]])
    (tmp_path/"models").mkdir()
    assert write_obj(tmp_path/"models/test.obj", {"m":[src]}, pos, ["m"]) == 1
    (returned, color), = emitted(tmp_path, {"parts":[{"pos":pos, "model":"test"}]}, Image.new("RGB", (16,16), "#639afb"))
    np.testing.assert_allclose(returned, src)
    assert color == (99,154,251)


def test_gate_passages_have_clear_centres(source):
    layers, local, vocab = source
    entries = json.loads((ROOT/"twin/landscape/gates.json").read_bytes())
    sources = list(landscape_subjects(ROOT, layers, local, vocab))
    points = {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers["places"]}
    ways = {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers["ways"] if f["geometry"]}
    for e in entries:
        solids = [b for item in sources if item.name.startswith("gate/"+e["place"]+"/") for b in item.blocks]
        assert len(solids) == 2
        line = ways[e["approach_way"]]
        mid = line.interpolate(line.project(points[e["place"]]))
        for x, z, yaw, offset, depth, width, _, _ in solids:
            cross = (mid.x - x)*np.cos(yaw)+(mid.y - z)*np.sin(yaw)-offset
            assert abs(cross)-width/2 > 2  # 4 m clear centred corridor
    lawn = [s for s in sources if s.name.startswith("site/")]
    assert lawn and all({m for m,_ in s.surfaces} == {"tile-white","lacquer-vermilion"} for s in lawn)

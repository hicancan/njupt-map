"""Both library eaves must have actual openings, not a striped slab or a balcony."""
from copy import deepcopy
import json

import numpy as np
import pytest
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.corner_shades import assemble, corner_shades


@pytest.fixture(scope="module")
def wing():
    layers = load_layers(ROOT, names=("campuses", "building_forms"))
    origin = origin_of(layers)
    spec = json.loads((ROOT / "twin/landscape/corner-shades/library-southwest.json").read_bytes())
    materials = json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes())
    wall, = [f for f in layers["building_forms"] if f["properties"]["id"] == spec["wall"]]

    def local(g):
        return project_local(g, origin)

    return layers, local, spec, materials, local(shape(wall["geometry"]))


@pytest.mark.parametrize(("quantized", "height"), [(False, 12.4), (True, 13)])
def test_each_return_has_both_perforated_soffits_and_a_deep_recess(wing, quantized, height):
    layers, local, spec, materials, outline = wing
    shade, = [s for s in corner_shades(ROOT, layers, local, materials, quantized=quantized)
              if s.key == spec["id"]]
    assert shade.owner == "仙林/图书馆"
    assert all(len(p.positions) == len(p.uvs) for p in shade.parts.values())
    assert sum(len(p.positions) for p in shade.parts.values()) // 3 <= 2400
    bounds = np.asarray(outline.bounds)
    if quantized:
        bounds = np.rint(bounds)
    # Each closed box contributes six faces, two triangles per face.
    boxes = []
    for mat, part in shade.parts.items():
        for box in np.asarray(part.positions).reshape(-1, 36, 3):
            box[:, :2] -= bounds[:2]
            boxes.append((mat, box.min(axis=0), box.max(axis=0)))
    assert max(high[2] for _, low, high in boxes) == pytest.approx(height)
    for along, count in enumerate((9, 12)):
        out = 1 - along
        # Section a metre off each wall. Exclude the solid corner and cut
        # through the entire height, so an infill slab hidden above also fails.
        cut = [(lo, hi) for _, lo, hi in boxes if lo[out] < -1 < hi[out] and lo[along] >= 0]
        assert len(cut) == count * 2
        for top in (height, height - spec["drop_m"]):
            row = [(lo, hi) for lo, hi in cut if lo[2] < top - .3 < hi[2]]
            assert len(row) == count
            row.sort(key=lambda pair: pair[0][along])
            end = 0
            for lo, hi in row:
                assert lo[along] - end > 1.15
                assert hi[out] >= 0 and lo[out] == pytest.approx(-spec["depth_m"] + .38)
                end = hi[along]
            assert end == pytest.approx(bounds[along + 2] - bounds[along])
        mid = [(mat, lo, hi) for mat, lo, hi in boxes if lo[2] < height - 1.6 < hi[2]]
        assert min(lo[out] for _, lo, _ in mid) >= -.28
        assert any(mat == spec["finishes"]["recess"] and hi[along] >= 15
                   for mat, _, hi in mid)


def test_wrong_wing_and_impossible_bays_do_not_generate_a_floating_roof(wing):
    layers, local, spec, materials, outline = wing
    wrong = deepcopy(layers)
    cap, = [f for f in wrong["building_forms"] if f["properties"]["id"] == spec["cap"]]
    cap["properties"]["building"] = "仙林/教1"
    with pytest.raises(ValueError, match="matching wing"):
        list(corner_shades(ROOT, wrong, local, materials))
    with pytest.raises(ValueError, match="bays"):
        assemble(dict(spec, bays=[20, 12]), outline, 12.4, materials, quantized=False)
    with pytest.raises(ValueError, match="finishes"):
        assemble(dict(spec, finishes={}), outline, 12.4, materials, quantized=False)

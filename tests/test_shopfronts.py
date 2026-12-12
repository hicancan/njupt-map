import json

import numpy as np
import pytest
from shapely.geometry import box, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.shopfronts import _render, shopfronts
from src.world.landmarks import shaped_rooms


@pytest.fixture
def scene():
    layers = load_layers(ROOT, names=("campuses", "surfaces", "buildings", "building_forms"))
    origin = origin_of(layers)
    materials = json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes())
    return layers, lambda g: project_local(g, origin), materials


def test_closed_shopfront_preserves_public_apron_and_dormitory(scene):
    unit, = shopfronts(ROOT, *scene)
    assert unit.plan.bounds == (218, -517, 229, -491)
    assert unit.plan.area == 112
    # Local mesh coordinates precede the half-node correction in world projection.
    assert unit.plan.distance(box(218.2, -505.8, 218.8, -505.2)) > 2.5
    assert all(len(unit.uv_m[k]) == len(p) for k, p in unit.surfaces.items())
    assert max(high for _, _, high in unit.volumes) == pytest.approx(3.2)
    screen = np.asarray(unit.surfaces["glass-dark"]).reshape(-1, 3, 3)
    normals = np.cross(screen[:, 1] - screen[:, 0], screen[:, 2] - screen[:, 0])
    assert np.all(normals[:, 0] < 0) and np.allclose(normals[:, 1:], 0)
    assert screen[:, :, 2].min() == pytest.approx(.35)
    assert screen[:, :, 2].max() == pytest.approx(2.7)


def test_packed_shopfront_has_recess_but_no_passage(scene):
    unit, = shopfronts(ROOT, *scene)
    cells = {tuple(cell): shapes for cell, shapes in
             shaped_rooms(unit, -15, lambda *_: True, lambda _: True)}
    assert len(cells) == 448
    assert cells[222, -13, -506] == [[-.35, -.5, -.5, .5, .5, .5]]
    assert min(b[0] for b in cells[222, -14, -506]) == -.5
    assert not any(x < 222 and z == -506 for x, _, z in cells)
    with pytest.raises(ValueError, match="level dry bearing"):
        shaped_rooms(unit, -15, lambda x, z, _: (x, z) != (222, -506), lambda _: True)


@pytest.mark.parametrize(("fault", "error"), [
    ("west", "paving edge"), ("material", "finishes"), ("inset", "section"),
])
def test_projection_rejects_unbound_or_malformed_frontage(scene, fault, error):
    layers, local, materials = scene
    row, = json.loads((ROOT / "twin/landscape/shopfronts.json").read_bytes())["rows"]

    def polygon(layer, key):
        source, = (f for f in layers[layer] if f["properties"]["id"] == key)
        return local(shape(source["geometry"]))

    if fault == "west":
        row["west_runs_m"][0][2] -= 1
    elif fault == "material":
        row["materials"]["roof"] = "unknown"
    else:
        row["section_m"]["reveal"] = 1
    with pytest.raises(ValueError, match=error):
        _render(row, polygon("surfaces", row["apron"]),
                polygon("building_forms", row["backdrop"]), 3.2, materials)

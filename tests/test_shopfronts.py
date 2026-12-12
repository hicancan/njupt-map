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
    screen = np.asarray(unit.surfaces["glass-blue"]).reshape(-1, 3, 3)
    normals = np.cross(screen[:, 1] - screen[:, 0], screen[:, 2] - screen[:, 0])
    assert np.all(normals[:, 0] < 0) and np.allclose(normals[:, 1:], 0)
    assert screen[:, :, 2].min() == pytest.approx(.225)
    assert screen[:, :, 2].max() == pytest.approx(2.6)


def test_packed_shopfront_has_recess_but_no_passage(scene):
    unit, = shopfronts(ROOT, *scene)
    cells = {tuple(cell): shapes for cell, shapes in
             shaped_rooms(unit, -15, lambda *_: True, lambda _: True)}
    assert len(cells) == 448
    assert cells[222, -13, -506] == [[.18, -.5, -.5, .5, .5, .5]]
    # The front 68 cm inside every original station now carries a single
    # 15 cm tread. No collision or nominal stepped access on the shared path.
    for s, n, w, _ in json.loads((ROOT / "twin/landscape/shopfronts.json").read_bytes())["rows"][0]["west_runs_m"]:
        for z in range(s,n):
            assert cells[w, -14, z] == [[-.5, -.5, -.5, .5, -.35, .5], [.18, -.35, -.5, .5, .5, .5]]
            assert (w-1, -14, z) not in cells
    assert not any(x < 222 and z == -506 for x, _, z in cells)
    with pytest.raises(ValueError, match="level dry bearing"):
        shaped_rooms(unit, -15, lambda x, z, _: (x, z) != (222, -506), lambda _: True)


@pytest.mark.parametrize(("fault", "error"), [
    ("west", "paving edge"), ("material", "finishes"), ("inset", "section"),
    ("opaque", "optics"), ("dark", "optics"), ("deep", "stations"), ("door", "panel"),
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
    elif fault == "opaque":
        row["materials"]["screen"] = "stone-dark-grey"
    elif fault == "dark":
        row["materials"]["lamp"] = "tile-warm-grey"
    elif fault == "deep":
        row["west_runs_m"][0][-1] = row["west_runs_m"][0][-2] + 1
    elif fault == "door":
        row["panels"][0] = "through"
    else:
        row["section_m"]["reveal"] = 1
    with pytest.raises(ValueError, match=error):
        _render(row, polygon("surfaces", row["apron"]),
                polygon("building_forms", row["backdrop"]), 3.2, materials)

def test_warm_display_sits_behind_glass_and_ends_at_opaque_back(scene):
    unit, = shopfronts(ROOT, *scene)
    assert unit.glazing == "glass-blue" and unit.lamp == "opal-warm"
    assert "enamel-ivory" in unit.surfaces
    by_material = {name: np.asarray(unit.surfaces[name]).reshape(-1, 3, 3)
                   for name in (unit.glazing, unit.lamp, unit.lining)}
    for s, n, w, e in json.loads((ROOT / "twin/landscape/shopfronts.json").read_bytes())["rows"][0]["west_runs_m"]:
        def depth(name):
            tris = by_material[name]
            y = tris[:, :, 1].mean(axis=1)
            return tris[(s < y) & (y < n), :, 0]
        assert w < depth(unit.glazing).min() < depth(unit.lamp).min()
        assert depth(unit.lamp).max() < depth(unit.lining).min() < e


def test_street_elevation_varies_piers_sills_and_window_setbacks(scene):
    row, = json.loads((ROOT/"twin/landscape/shopfronts.json").read_bytes())["rows"]
    displays = [p for p in row["panels"] if p["kind"] == "display"]
    assert len({tuple(p["piers_m"]) for p in displays}) == len(displays)
    assert len({p["sill_m"] for p in displays}) == len(displays)
    assert len({p["depth_m"] for p in displays}) == len(displays)
    unit, = shopfronts(ROOT,*scene)
    verts = np.asarray(unit.surfaces[unit.glazing]).reshape(-1,3,3)
    for (s,n,_,_),panel in zip(row["west_runs_m"],row["panels"],strict=True):
        mask = (s < verts[:,:,1].mean(axis=1)) & (verts[:,:,1].mean(axis=1) < n)
        face = verts[mask]
        a,b = panel["piers_m"]
        assert face[:,:,1].min() == pytest.approx(s+a)
        assert face[:,:,1].max() == pytest.approx(n-b)

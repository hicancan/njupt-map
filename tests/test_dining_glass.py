"""Oblique entrance relief is backed by the actual face, outside the open route."""
import json

import numpy as np
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.entry_porticos import porticos
from src.world.landmarks import portico_subjects


def test_two_glass_brick_bays_have_no_lower_mesh_across_the_door():
    layers = load_layers(ROOT, names=("campuses", "building_forms", "entrances"))
    origin = origin_of(layers)

    def local(g):
        return project_local(g, origin)

    key = "仙林/一食堂/西口玻璃砖"
    mats = json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes())
    stair = json.loads((ROOT / "twin/landscape/entry-steps/dining-one-west.json").read_bytes())
    door = next(local(shape(f["geometry"])) for f in layers["entrances"]
                if f["properties"]["id"] == stair["entrance"])
    screen, = [p for p in porticos(ROOT, layers, local, mats) if p.key == key]
    relief, = [p for p in portico_subjects(ROOT, layers, local, mats) if p.name == "portico/" + key]
    assert not (relief.blocks or relief.supports)
    assert relief.owner == "仙林/一食堂"
    assert len(screen.parts) == 6
    assert len(screen.parts["glass-block-grey"]) == 4 * 12
    u, v = map(np.array, (screen.frame.u, screen.frame.v))
    theta = np.deg2rad(stair["bearing_deg"])
    assert np.allclose(u, -np.array([np.sin(theta), np.cos(theta)]))
    assert np.isclose(u @ np.array(door.coords[0]), screen.wall, atol=.01)
    bottom = 1 + stair["rises"] * stair["rise_m"]
    radius = np.abs(u).sum() / 2
    for material, xyz in relief.surfaces:
        assert len(xyz) == len(relief.relief_uv[material])
        width = ((xyz[:, :2] - door.coords[0]) @ v).reshape(-1, 3)
        below = xyz[:, 2].reshape(-1, 3).min(axis=1) < bottom + 2.5
        # The full 2.3 m centre bank is physically and visually unobstructed.
        assert ((width[below].min(axis=1) >= 1.14) | (width[below].max(axis=1) <= -1.14)).all()
        depth = screen.wall - (xyz[:, :2] @ u)
        if material == "glass-block-grey":
            assert depth.min() > radius and depth.max() < .85
            assert (abs(width) > 3.7).all()
        if material == "tile-white":
            assert depth.min() < -radius and depth.max() > radius


def test_west_sidelights_are_thin_after_seating_and_the_reveal_is_warm():
    layers = load_layers(ROOT, names=("campuses", "building_forms", "entrances"))
    origin = origin_of(layers)
    mats = json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes())
    key = "仙林/一食堂/西口玻璃砖"

    def local(g):
        return project_local(g, origin)

    screen, = [p for p in porticos(ROOT, layers, local, mats) if p.key == key]
    relief, = [p for p in portico_subjects(ROOT, layers, local, mats) if p.name == "portico/" + key]
    u = np.array(screen.frame.u)
    materials = dict(relief.surfaces)
    # Measure installed spans in normal coordinates, not the original JSON.
    # Negative depths expand across the voxel wall: only the returns, never
    # the panels beside the open leaves, should become full-depth surfaces.
    def lower_depths(name):
        points = materials[name]
        return screen.wall - points[points[:, 2] < 4, :2] @ u

    glass = lower_depths("glass-dark")
    lining = lower_depths("facade-oxide-orange")
    assert 0 < np.ptp(glass) < .10
    assert lining.min() < 0 < glass.min() < glass.max() < lining.max()
    # Beyond the door, sight lines back towards the room must not cross
    # a solid dark tunnel made by the two side panes.
    assert glass.min() > .5

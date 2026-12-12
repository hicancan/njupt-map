"""The south approach still leads to the mapped 02, not a borrowed west entrance."""
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString, shape

from src.map.authored import load_layers, origin_of, project_local
from src.map.entry_porticos import assemble, dimensions
from src.world.landmarks import portico_subjects


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def entry():
    layers = load_layers(ROOT, names=("campuses", "building_forms", "entrances", "surfaces", "ways"))
    origin = origin_of(layers)
    spec = json.loads((ROOT / "twin/landscape/porticos/library-south.json").read_bytes())
    mats = json.loads((ROOT / "twin/vocabulary/materials.json").read_bytes())

    def local(g):
        return project_local(g, origin)

    def lookup(layer, key):
        feature, = [f for f in layers[layer] if f["properties"]["id"] == key]
        return local(shape(feature["geometry"]))

    return layers, local, lookup, mats, spec


def test_library_porch_and_steps_use_the_same_walking_axis(entry):
    layers, local, lookup, mats, spec = entry
    stair = json.loads((ROOT / "twin/landscape/entry-steps/library-south.json").read_bytes())
    assert stair["entrance"] == spec["entrance"] == "仙林/图书馆/entrance/02"
    door = lookup("entrances", spec["entrance"])
    court = lookup("surfaces", stair["apron"])
    assert court.covers(door) and lookup("ways", "仙林/way/4021").distance(door) < .2
    assert court.covers(LineString([(door.x, door.y), (door.x, door.y - 10)]))
    assert stair["rises"] * stair["rise_m"] + 1 == spec["landing_m"]
    assert spec["facing"] == "S" and stair["bearing_deg"] == 180
    panel, = [s for s in portico_subjects(ROOT, layers, local, mats)
              if s.name == "portico/" + spec["id"]]
    assert not panel.blocks and not panel.supports and panel.owner == spec["building"]
    # No new collision nodes or painted signage; these are the shared house finishes.
    assert set(panel.relief_uv) == {
        "concrete-light", "tile-white", "tread-painted-cyan", "alu-grey", "glass-dark", "glass-blue"
    }
    for mat, xyz in panel.surfaces:
        assert np.isfinite(xyz).all() and len(xyz) == len(panel.relief_uv[mat])
        assert len(xyz) % 3 == 0
    wall_y = round(lookup("building_forms", spec["form"]).bounds[1])
    all_xyz = np.concatenate([xyz for _, xyz in panel.surfaces])
    front = all_xyz[all_xyz[:, 1] < wall_y - 2]
    assert front[:, 2].min() >= spec["landing_m"] + 2.5
    cover = front[front[:, 2] < 6]
    assert min(cover[:, 0]) < door.x - stair["width_m"]/2
    assert max(cover[:, 0]) > door.x + stair["width_m"]/2


def test_refuse_unsupported_overhang_and_low_clearance(entry):
    _, _, lookup, mats, spec = entry
    door = lookup("entrances", spec["entrance"])
    wall = lookup("building_forms", spec["form"])
    for change, reason in [
        ({"bounds_m": [-80, 0, 4, -72, 2, 4.8]}, "not backed"),
        ({"bounds_m": [-1, 0, 3, 1, 1, 3.5]}, "walking clearance"),
        ({"material": "local-paint"}, "unknown portico material"),
    ]:
        broken = deepcopy(spec)
        broken["groups"][0]["members"][0].update(change)
        with pytest.raises(ValueError, match=reason):
            assemble(broken, door, wall, mats)
    for repeat in ([10000, 1, 0, 0], [True, 0, 0, 0], [2, np.nan, 0, 0]):
        with pytest.raises(ValueError, match="dimensions"):
            list(dimensions({"bounds_m": [0, 0, 0, 1, 1, 1], "repeat": repeat}))


def test_park_exit_north_eave_has_anchored_wide_bays_without_a_new_wall(entry):
    layers, local, _, mats, _ = entry
    spec = json.loads((ROOT / "twin/landscape/porticos/park-east-facing-ribs.json").read_bytes())
    subject, = (s for s in portico_subjects(ROOT, layers, local, mats)
                if s.name == "portico/" + spec["id"])
    assert subject.owner == "仙林/一食堂"
    assert not subject.blocks and not subject.supports
    assert set(subject.relief_uv) == {"paint-grey", "concrete-light", "tile-white"}
    points = np.concatenate([points for _, points in subject.surfaces])
    assert np.isfinite(points).all()
    assert points[:, 2].min() > 7.4 and points[:, 2].max() < 12.2
    wide = list(dimensions(spec["groups"][1]["members"][0]))
    assert len(wide) == 5
    assert all(4.0 < following[0] - current[3] < 4.2
               for current, following in zip(wide, wide[1:]))

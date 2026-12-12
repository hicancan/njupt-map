"""Walk the quantization boundary on both sides, not just one chosen centreline."""
import json

import numpy as np
import pytest
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.columns import surfaces, terrain
from src.world.format import MISSING, SURFACES
from src.world.grade_seams import neighbours
from src.world.grid import Grid
from src.world.walk_grade import walk_columns


@pytest.fixture(scope="module")
def sample():
    layers = load_layers(ROOT, names=("campuses", "terrain", "ways", "surfaces", "sports", "waters", "greens"))
    origin = origin_of(layers)
    grid = Grid(28, -688, 58, 88)
    local = lambda f: project_local(shape(f["geometry"]), origin)
    raw, _, levels = terrain(layers, grid, local)
    surf, water = surfaces(ROOT, layers, grid, local, raw.copy(), levels)
    fields = dict(ground=np.rint(raw), water=water, surf=surf, building=np.zeros(grid.shape))
    return layers, origin, grid, fields, raw


def test_gate_lanes_keep_their_material_and_rejoin_at_both_ends(sample):
    layers, origin, grid, fields, raw = sample
    cols = walk_columns(ROOT, *sample, set())

    def idx(p):
        return p[1] - grid.z0, p[0] - grid.x0

    def old(p):
        return int(fields["ground"][idx(p)]) * 8 + 4

    def after(p):
        return cols[p][0] if p in cols else old(p)

    for x, z in ((64, -640), (44, -654)):
        a, b = (x, z-1), (x, z)
        assert 0 < raw[idx(b)] - raw[idx(a)] < .01
        assert old(b) - old(a) == 8
        assert after(b) == after(a)
        assert after((x, z-14)) == old((x, z-14))
        assert after((x, z+14)) == old((x, z+14))
    assert sum(SURFACES[m] == "path" for _, m in cols.values()) >= 300
    for p, (h, material) in cols.items():
        assert fields["surf"][idx(p)] == material
        assert SURFACES[material] in ("grass", "path")
        assert fields["water"][idx(p)] == MISSING
        for q in neighbours(*p):
            lane = "path" in (SURFACES[material], SURFACES[fields["surf"][idx(q)]])
            assert abs(after(q) - h) <= (1 if lane else max(3, abs(old(q) - old(p))))


def test_no_softening_explicit_steps_water_walls_or_real_slopes(sample):
    layers, origin, grid, fields, raw = sample
    full = np.ones(grid.shape, dtype=int)
    for key, value in (("water", full), ("building", full), ("surf", full * SURFACES.index("steps"))):
        assert not walk_columns(ROOT, layers, origin, grid, fields | {key: value}, raw, set())
    # Preserve a genuine terrain break even when the packed integer data are identical.
    assert not walk_columns(ROOT, layers, origin, grid, fields, fields["ground"], set())
    fixed = {(x, z) for x in range(37, 73) for z in range(-670, -620)}
    assert not walk_columns(ROOT, *sample, fixed)


def test_walk_scope_must_reference_a_pedestrian_way(tmp_path, sample):
    for name in ("world", "twin/landscape"):
        (tmp_path / name).mkdir(parents=True)
    rules = "twin/landscape/ground.json"
    (tmp_path / rules).write_bytes((ROOT / rules).read_bytes())
    (tmp_path / "world/finished-walks.json").write_text(json.dumps(["仙林/way/0848"]))
    with pytest.raises(ValueError, match="pedestrian"):
        walk_columns(tmp_path, *sample, set())

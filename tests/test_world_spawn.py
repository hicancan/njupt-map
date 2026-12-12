import json

import numpy as np
import pytest
import zstandard

from src.world.format import ARRAYS, MISSING, SURFACES
from src.world.grid import Grid
from src.world.spawn import WEST_APPROACH_SPAWN_XZ, require_open_spawn, west_approach_indices


def test_reviewed_west_cell_is_not_nearest_or_fallback():
    x, z = WEST_APPROACH_SPAWN_XZ
    g = Grid(int(x) - 1, int(z) - 2, 4, 4)
    surfaces = np.full(g.shape, SURFACES.index("asphalt"))
    water = np.full(g.shape, MISSING)
    buildings = np.zeros(g.shape, dtype=int)
    j, i = west_approach_indices(g, surfaces, water, buildings)
    assert (g.xs[i], g.zs[j]) == (48.5, -828.5)
    for a, bad in ((surfaces, SURFACES.index("grass")), (water, -17), (buildings, 2)):
        old = a[j, i]
        a[j, i] = bad
        with pytest.raises(ValueError, match="lost its dry"):
            west_approach_indices(g, surfaces, water, buildings)
        a[j, i] = old


def test_full_entry_column_is_clear_for_unmodified_bridge(tmp_path):
    raw = b"".join(np.full(1, -17 if name == "ground" else 0, dtype=dt).tobytes()
                   for name, _, dt in ARRAYS)
    (tmp_path / "campus.bin").write_bytes(zstandard.ZstdCompressor().compress(raw))
    meta = {"w": 1, "h": 1, "x0": 48, "z0": -829, "spawn": [48.5, -828.5]}
    lm = {"subjects": [], "shaped": [], "solid": [], "covered": []}
    finish = tmp_path / "finished.json"
    landmarks = tmp_path / "landmarks.json"
    finish.write_text(json.dumps({"columns": []}))
    landmarks.write_text(json.dumps(lm))
    require_open_spawn(tmp_path, meta)
    lm["subjects"] = [{"parts": [{"pos": [48, -13, -829]}]}]
    landmarks.write_text(json.dumps(lm))
    with pytest.raises(ValueError, match="lost its bridge entry clearance"):
        require_open_spawn(tmp_path, meta)
    landmarks.write_text(json.dumps({"subjects": []}))
    finish.write_text(json.dumps({"columns": [[48, -829, -17, "partial"]] }))
    with pytest.raises(ValueError, match="regular pavement"):
        require_open_spawn(tmp_path, meta)

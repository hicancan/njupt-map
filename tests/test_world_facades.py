"""A rule can recolour owned shell columns, never grow a volume."""
import json

import numpy as np
import pytest
import zstandard

from src.world import facades
from src.world.format import ARRAYS


def setup_plan(tmp_path, monkeypatch, **override):
    root = tmp_path / "root"
    mod = tmp_path / "mod"
    (root / "twin/buildings").mkdir(parents=True)
    (root / "twin/vocabulary").mkdir()
    mod.mkdir()
    record = {"properties": {"id": "local/example", "levels": 2, "height_m": 8}}
    monkeypatch.setattr(facades, "load_layers", lambda *_, **__: {"buildings": [record], "building_forms": []})
    def dump(path, obj):
        path.write_text(json.dumps(obj))
    rule = {"bay_m": 5, "pier_m": 1, "glass": "window", "range_m": [1,7], **override}
    dump(root / "twin/buildings/example.json", {"id": "local/example", "world_facade": [rule]})
    dump(root / "twin/vocabulary/materials.json", {
        "window": {"pattern": {"kind": "glass"}},
        "stone": {"pattern": {"kind": "stone"}},
    })
    dump(mod / "campus.json", {"w": 4, "h": 2, "x0": -11, "z0": 7, "building_ids": ["", "local/example"]})
    raw = bytearray()
    for name, _, dtype in ARRAYS:
        values = [[1,1,0,1],[0,0,1,0]] if name == "building" else np.zeros((2,4))
        raw += np.asarray(values,dtype=dtype).tobytes()
    (mod / "campus.bin").write_bytes(zstandard.ZstdCompressor().compress(raw))
    return root,mod


def test_facade_ranges_and_owner_runs_are_reproducible(tmp_path, monkeypatch):
    root,mod=setup_plan(tmp_path,monkeypatch)
    [plan]=facades.compile_plan(root,mod)
    assert plan["range"]==[1,7]
    assert plan["origin"]==[-11,7]
    assert plan["storeys"]==[0,4]
    assert plan["runs"]==[[7,-11,-9],[7,-8,-7],[8,-9,-8]]
    first=(mod/"facades.json").read_bytes()
    facades.compile_plan(root,mod)
    assert first==(mod/"facades.json").read_bytes()


@pytest.mark.parametrize('override',[
    {"range_m":[7,1]},
    {"glass":"stone"},
    {"bay_m":1},
    {"pier_m":4.25},
    {"solid":"stone"},
    {"unknown":True},
])
def test_invalid_facade_rejected(tmp_path, monkeypatch, override):
    root,mod=setup_plan(tmp_path,monkeypatch,**override)
    with pytest.raises(ValueError):
        facades.compile_plan(root,mod)
    assert not (mod / "facades.json").exists()

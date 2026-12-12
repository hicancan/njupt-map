import hashlib
import io
import json
import tarfile

import pytest
import zstandard

from src.world.release_runtime import CAMPUS, LIFE, MODS, REQUIRED_ACTIVATION, digest, inspect, verify


def mock_pack(tmp_path, fingerprint=None, extra=None):
    raw = io.BytesIO()
    files = {LIFE+"init.lua": b"return core.sha1(d)", MODS+"campus/init.lua":b"-- loaded"}
    data = {n: n.encode() for n in ("campus.json","campus.bin","finished.json","bridge.json")}
    hashes = {k: hashlib.sha1(v).hexdigest() for k,v in data.items()}
    hashes.update(fingerprint or {})
    files[LIFE+"tracks.json"] = json.dumps({"fingerprint":hashes}).encode()
    files.update({CAMPUS+k:v for k,v in data.items()})
    files.update(extra or {})
    with tarfile.open(fileobj=raw,mode="w") as t:
        for name,contents in files.items():
            item=tarfile.TarInfo(name); item.size=len(contents)
            t.addfile(item,io.BytesIO(contents))
    path=tmp_path/"test.pack"
    path.write_bytes(zstandard.ZstdCompressor().compress(raw.getvalue()))
    return path


def test_stale_campus_input_and_new_unreviewed_consumer_fail(tmp_path):
    with pytest.raises(ValueError,match="campus_life fingerprint mismatch: campus.bin"):
        inspect(mock_pack(tmp_path,{"campus.bin":"0"*40}))
    with pytest.raises(ValueError,match="coverage changed"):
        inspect(mock_pack(tmp_path,extra={MODS+"future/init.lua":b"minetest.sha256(data)"}))


def test_runtime_must_prove_mod_active_and_have_no_self_shutdown(tmp_path):
    pack=mock_pack(tmp_path)
    runtime={"pack_sha256":digest(pack),"loaded_mods":["campus","campus_life"],"active_mods":sorted(REQUIRED_ACTIVATION["campus_life"])}
    assert verify(pack,runtime,["ready"])["status"]=="passed"
    with pytest.raises(ValueError,match="did not prove guarded mods"):
        verify(pack,{**runtime,"active_mods":[]},["ready"])
    with pytest.raises(ValueError,match="shutdown"):
        verify(pack,runtime,["WARNING[ServerStart]: [campus_life] Unreviewed local surface data; ambient activity disabled"])
    with pytest.raises(ValueError,match="did not load packaged"):
        verify(pack,{**runtime,"loaded_mods":["campus_life"]},["ready"])


def test_bridge_geometry_must_match_the_activity_fingerprint(tmp_path):
    with pytest.raises(ValueError, match="campus_life fingerprint mismatch: bridge.json"):
        inspect(mock_pack(tmp_path, extra={CAMPUS + "bridge.json": b"changed bridge"}))


def test_ambient_sweep_fails_closed_near_bridge():
    import sys
    from pathlib import Path
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "experiments/campus-life"))
        from derive_mobility import require_bridge_clear
        from inspect_routes import bridge_footprint
        footprint = bridge_footprint({"version": 1, "columns": [[0, 0, 5, 4, 1, 1, 0, 0]]})
        require_bridge_clear(footprint, [(-2, 1.5), (2, 1.5)], "walker")
        with pytest.raises(ValueError, match="bridge collision"):
            require_bridge_clear(footprint, [(-2, 1.5), (2, 1.5)], "cycle")
        with pytest.raises(ValueError, match="bridge collision"):
            require_bridge_clear(footprint, [(-2, 0), (2, 0)], "walker")

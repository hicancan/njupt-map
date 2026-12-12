"""Offline release-gate tests. The real consumer is a required, pinned release input."""
from hashlib import sha256
from io import BytesIO
import json
import subprocess
import tarfile
from zipfile import ZipFile

import pytest
import zstandard

from src.world.release_diff import CAMPUS, digest
from src.world.release_places import main, ROUTES

TAG = "world-v1.0.25"
POINT = {"type": "Feature", "properties": {"id": "仙林/南门"},
         "geometry": {"type": "Point", "coordinates": [118.9, 32.1]}}


def put(path, data):
    path.write_bytes(json.dumps(data).encode())


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()


@pytest.fixture
def case(tmp_path):
    layer = tmp_path / "map/layers/places.geojson"
    layer.parent.mkdir(parents=True)
    put(layer, {"type": "FeatureCollection", "name": "places", "features": [POINT]})
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "map")
    git(tmp_path, "-c", "user.name=hicancan", "-c", "user.email=187192390+hicancan@users.noreply.github.com",
        "commit", "-qm", "test(world): stage an authored point")
    source = git(tmp_path, "rev-parse", "HEAD")
    blob = BytesIO()
    header = {"format": "njupt-campus-columns", "version": 1, "arrays": ["surf:u8", "building:u16"],
              "crs": "EPSG:32650", "datum_height_m": 33.5, "origin_easting_northing": [680000, 3550000],
              "h": 1, "w": 1, "x0": 48, "z0": -829}
    with tarfile.open(fileobj=blob, mode="w") as archive:
        for name, raw in (("campus.json", json.dumps(header).encode()),
                          ("campus.bin", zstandard.ZstdCompressor().compress(bytes(3)))):
            item = tarfile.TarInfo(CAMPUS + name)
            item.size = len(raw)
            archive.addfile(item, BytesIO(raw))
    pack = tmp_path / "world.pack"
    pack.write_bytes(zstandard.ZstdCompressor().compress(blob.getvalue()))
    diff = tmp_path / "release-diff.json"
    put(diff, {"status": "passed", "candidate_source": source, "candidate_sha256": digest(pack)})
    # Only exercise the call boundary here; never copy the private deployment implementation into CI.
    consumer = tmp_path / "arrivals.py"
    consumer.write_bytes(b"""
def compile_index(doc, pack, world_sha, places_sha, *, with_spawn):
    assert with_spawn and pack.is_file() and doc["world"]["sha256"] == world_sha
    return {"source": {"version": doc["version"], "commit": doc["source_commit"],
            "placesSha256": places_sha, "worldSha256": world_sha},
            "places": {doc["features"][0]["properties"]["id"]: [48, -15, -829]}, "unavailable": {}}, [48, -15, -829]
""")
    return {"--root": str(tmp_path), "--source": source, "--release-tag": TAG,
            "--pack": str(pack), "--pack-sha256": digest(pack), "--diff": str(diff),
            "--arrivals": str(consumer), "--arrivals-sha256": digest(consumer),
            "--places": str(tmp_path / "places.json")}


def cli(action, case):
    main([action, *(s for item in case.items() for s in item)])


def seal(tmp_path, case, bad=None):
    pins = {"source_commit": case["--source"], "pack_sha256": case["--pack-sha256"]}
    gate = {"schema": "world-walk/v1", "pass": True, **pins, "routes": {}}
    walk = tmp_path / "walk-evidence.zip"
    plan = {"schema": "world-walk-policy/v1", "routes": {}}
    with ZipFile(walk, "w") as archive:
        for key in ROUTES:
            def artifact(name):
                raw = name.encode()
                path = f"{key}/{name}"
                corrupt = bad == "trace" and path == "axis/trace.jsonl"
                archive.writestr(path, b"wrong" if corrupt else raw)
                return {"path": path, "sha256": sha256(raw).hexdigest()}

            target = {"id": key, "x": 1, "z": 2, "radius_m": 3}
            plan["routes"][key] = {"target": target}
            gate["routes"][key] = {
                **pins, "status": "PASS", "target": target.copy(), "trace": artifact("trace.jsonl"),
                "client": artifact("client.json"), "raf": artifact("raf.json"),
                "pulse_log": artifact("pulse.json"),
                "shots": [{"kind": k, **artifact(k + ".png")} for k in ("start", "end")],
            }
        if bad == "target":
            gate["routes"]["axis"]["target"]["id"] = "wrong"
        if bad == "route":
            gate["routes"]["canteen"]["source_commit"] = "a" * 40
        if bad == "status":
            gate["routes"]["shops"]["status"] = "UNVERIFIED"
        if bad == "source":
            gate["source_commit"] = "a" * 40
        if bad == "missing":
            del gate["routes"]["lakepath"]
        archive.writestr("walk-gate.json", json.dumps(gate))
        archive.writestr("walk-policy.json", json.dumps(plan))
    return {**case, "--places-sha256": digest(tmp_path / "places.json"),
            "--walk": str(walk), "--walk-sha256": digest(walk)}


@pytest.mark.parametrize("value", ["1.0.24", "v1.0.25", "world-v1.0", "world-v1.00.25",
                                   "world-v1.0.25-rc1", "world-v1.0.25.1.2", "world-v1.0.25\n", None])
def test_explicit_complete_tag_required(value, capsys):
    with pytest.raises(SystemExit):
        main(["generate", *(["--release-tag", value] if value else [])])
    error = capsys.readouterr().err.split("error: ")[-1]
    assert "--release-tag" in error
    if value:
        assert "expected a full world-v" in error


@pytest.mark.parametrize("version", [TAG, "world-v1.0.24.1"])
def test_sidecar_from_real_git_source_and_packed_header(tmp_path, case, version, capsys):
    case["--release-tag"] = version
    cli("generate", case)
    assert json.loads(capsys.readouterr().out)["status"] == "generated"
    raw = (tmp_path / "places.json").read_bytes()
    doc = json.loads(raw)
    assert raw.endswith(b"\n") and b"\r" not in raw
    assert (doc["version"], doc["features"], doc["source_commit"]) == (version, [POINT], case["--source"])
    assert doc["world"]["grid"]["z0"] == -829 and doc["world"]["bytes"] == (tmp_path / "world.pack").stat().st_size
    with pytest.raises(FileExistsError):
        cli("generate", case)
    complete = seal(tmp_path, case)
    cli("verify", complete)
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "passed" and receipt["walk_sha256"] == complete["--walk-sha256"]
    for field in ("--pack-sha256", "--places-sha256", "--walk-sha256"):
        with pytest.raises(ValueError, match="checksum"):
            cli("verify", {**complete, field: "0" * 64})
    for wrong in ("1.0.25", "world-v1.0.23"):
        put(tmp_path / "places.json", dict(doc, version=wrong))
        with pytest.raises(ValueError, match="release tag"):
            cli("verify", {**complete, "--places-sha256": digest(tmp_path / "places.json")})


@pytest.mark.parametrize("bad", ["source", "missing", "status", "route", "trace", "target"])
def test_new_archive_checksum_cannot_excuse_wrong_walk(tmp_path, case, bad):
    cli("generate", case)
    with pytest.raises(ValueError, match="walk|evidence|route"):
        cli("verify", seal(tmp_path, case, bad))


def test_unreviewed_consumer_and_deployment_failure_leave_no_output(tmp_path, case):
    path = tmp_path / "arrivals.py"
    path.write_bytes(b"def compile_index(*a, **kw): raise ValueError('deployment rejected')\n")
    with pytest.raises(ValueError, match="checksum"):
        cli("generate", case)
    with pytest.raises(ValueError, match="deployment rejected"):
        cli("generate", {**case, "--arrivals-sha256": digest(path)})
    assert not (tmp_path / "places.json").exists()


def test_same_bytes_need_approved_source_and_release_diff(tmp_path, case):
    with pytest.raises(ValueError, match="source commit"):
        cli("generate", {**case, "--source": "a" * 40})
    put(tmp_path / "release-diff.json", {"status": "passed", "candidate_source": "a" * 40,
                                         "candidate_sha256": case["--pack-sha256"]})
    with pytest.raises(ValueError, match="release diff"):
        cli("generate", case)
    put(tmp_path / "map/layers/places.geojson", {})
    with pytest.raises(ValueError, match="dirty release source"):
        cli("generate", case)
    assert not (tmp_path / "places.json").exists()

def test_existing_tag_on_a_different_source_is_not_reused(tmp_path, case):
    git(tmp_path, "tag", TAG)
    git(tmp_path, "-c", "user.name=hicancan", "-c", "user.email=187192390+hicancan@users.noreply.github.com",
        "commit", "--allow-empty", "-qm", "test(world): advance the local source")
    with pytest.raises(ValueError, match="tag points to a different source"):
        cli("generate", {**case, "--source": git(tmp_path, "rev-parse", "HEAD")})
    assert not (tmp_path / "places.json").exists()

"""The reader must detect swapped IDs, corrupt individual cells and flipped north."""
import hashlib
import io
import json
import tarfile

import numpy as np
import pytest
from PIL import Image
from shapely.geometry import MultiPolygon, Polygon, box
import zstandard

from src.world import audit as qa


def fixture(tmp_path, monkeypatch, *, bad_surface=False, bad_building=False, swap_ids=False,
            thin_shell=False):
    expected_s = np.array([[1, 2, 3], [4, 5, 6]], dtype="u1")
    expected_b = np.array([[0, 1, 2], [2, 1, 0]], dtype="<u2")
    ids = ["", "仙林/甲", "仙林/乙"]
    base = np.array([[0, -10, 4], [0, -10, 0]], dtype="<i2")
    top = np.array([[-32768, 12, 5], [15, 12, -32768]], dtype="<i2")
    reference = ([4.0, 3.0], (-3, 1, 3, 2), ids, expected_s, expected_b)
    monkeypatch.setattr(qa, "source_reference", lambda root, with_massing=False:
        (*reference, base, top) if with_massing else reference)
    h = {"format": "njupt-campus-columns", "version": 1, "w": 3, "h": 2, "x0": -3,
         "z0": 1, "origin_easting_northing": [4.0, 3.0], "surfaces": list(qa.SURF),
         "arrays": ["ground:i16", "surf:u8", "building:u16", "base:i16", "top:i16"],
         "building_ids": ids if not swap_ids else ["", ids[2], ids[1]]}
    s, b = expected_s.copy(), expected_b.copy()
    if bad_surface:
        s[1, 0] = 0
    if bad_building:
        b[0, 2] = 1
    actual_base = base.copy()
    if thin_shell:
        actual_base[0, 1] = 11  # capped 22-node walls have disappeared
    compressed = zstandard.ZstdCompressor().compress(bytes(12) + s.tobytes() + b.tobytes()
                                                    + actual_base.tobytes() + top.tobytes())
    pack = tmp_path / "world.pack"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, body in (("campus.bin", compressed), ("campus.json", json.dumps(h).encode())):
            member = tarfile.TarInfo(qa.MEMBER + name)
            member.size = len(body)
            tar.addfile(member, io.BytesIO(body))
    pack.write_bytes(zstandard.ZstdCompressor().compress(buf.getvalue()))
    return pack


@pytest.mark.parametrize("thin_shell", [False, True])
def test_archive_massing_check_rejects_a_roof_without_its_lower_form(tmp_path, monkeypatch, thin_shell):
    pack = fixture(tmp_path, monkeypatch, thin_shell=thin_shell)
    out = tmp_path / "audit"
    assert qa.main(["--require-massing", "--pack", str(pack), "--output", str(out)]) == int(thin_shell)
    result = json.loads((out / "report.json").read_text())
    assert result["massing_base_mismatches"] == int(thin_shell)
    assert result["massing_top_mismatches"] == result["building_mismatches"] == 0
    # The expected elevated one-layer slab on a separate column passes.
    # The build guard rejects the same bad column from a staged mod.
    stage = tmp_path / "staged"
    stage.mkdir()
    stream = io.BytesIO(zstandard.ZstdDecompressor().decompress(pack.read_bytes()))
    with tarfile.open(fileobj=stream, mode="r") as archive:
        for name in ("campus.bin", "campus.json"):
            (stage / name).write_bytes(archive.extractfile(qa.MEMBER + name).read())
    if thin_shell:
        with pytest.raises(ValueError, match=r"1 bases, 0 tops.*\[-10,12\), got \[11,12\)"):
            qa.require_massing(tmp_path, stage)
    else:
        qa.require_massing(tmp_path, stage)


def test_export_north_up_from_actual_archive(tmp_path, monkeypatch):
    pack = fixture(tmp_path, monkeypatch)
    out = tmp_path / "export"
    assert qa.main(["--pack", str(pack), "--output", str(out)]) == 0
    report = json.loads((out / "report.json").read_text())
    assert report["pack_sha256"] == hashlib.sha256(pack.read_bytes()).hexdigest()
    assert report["passed"] is True and report["cells"] == 6
    assert np.asarray(Image.open(out / "surfaces.png")).tolist() == [[4, 5, 6], [1, 2, 3]]
    assert np.asarray(Image.open(out / "buildings.png")).tolist() == [[2, 1, 0], [0, 1, 2]]
    assert np.count_nonzero(np.asarray(Image.open(out / "diff.png"))) == 0


@pytest.mark.parametrize("mutate, counts", [
    ({"bad_surface": True}, (1, 0)), ({"bad_building": True}, (0, 1)), ({"swap_ids": True}, (0, 4)),
])
def test_corruption_is_a_failing_gate(tmp_path, monkeypatch, mutate, counts):
    pack = fixture(tmp_path, monkeypatch, **mutate)
    out = tmp_path / "audit"
    assert qa.main(["--pack", str(pack), "--output", str(out)]) == 1
    result = json.loads((out / "report.json").read_text())
    assert (result["surface_mismatches"], result["building_mismatches"]) == counts
    assert result["passed"] is False
    if "bad_surface" in mutate:
        assert result["examples"] == [{"x": -3, "z": 2, "expected": [4, 2], "actual": [0, 2]}]


def test_scanline_holes_islands_and_strict_half_cell_edges():
    outer, hole = box(.5, .5, 6.5, 6.5), box(1.5, 1.5, 4.5, 4.5)
    geom = MultiPolygon([Polygon(outer.exterior.coords, [hole.exterior.coords]), box(8, 1, 9, 2)])
    cells = {(i, j) for j, a, b in qa.spans(geom, (0, 0, 10, 8)) for i in range(a, b)}
    expected = {(x, z) for x in range(1, 6) for z in range(1, 6)
                if not (1 <= x <= 4 and 1 <= z <= 4)} | {(8, 1)}
    assert cells == expected

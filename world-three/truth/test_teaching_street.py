"""Physical scene, floor grain and audit guards for the teaching-street slice."""
import os
from pathlib import Path

import numpy as np
import pytest

from campus_forms import campus_chunks
from compile import Scene


def test_no_silent_detail_without_floor_pass():
    with pytest.raises(ValueError, match="window-band"):
        campus_chunks(None, None, None, authored_hosts=(), teaching_identity=True)


@pytest.fixture(scope="module")
def preview():
    if not os.getenv("GATE_PACK"):
        pytest.skip("set pinned world pack")
    scene = Scene(Path(os.environ["GATE_PACK"]))
    # Use precisely the published form layer; not the five extra branch forms.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from build_campus_skeleton import form_layer
    hosts = {"仙林/圆楼", "仙林/南门", "仙林/教1", "仙林/教2", *scene.hosts.values()}

    def write(out, name, data):
        out[name] = data
        return {"file": name}

    def emit(**kwargs):
        data = {}
        _, report = campus_chunks(scene, data, write, authored_hosts=hosts, forms=form_layer(),
                                  bands="primary", **kwargs)
        return data, report

    return scene, emit(), emit(teaching_identity=True)


def triangles(data, material):
    xyz = np.asarray(data["positions_enu"]).reshape(-1, 3)
    row, = (r for r in data["groups"] if r["id"] == material)
    return xyz[np.array(row["indices"]).reshape(-1, 3)]


def test_only_two_visual_tiles_change_and_no_roof_rebuild(preview):
    _, (before, old), (after, new) = preview
    assert before.keys() == after.keys()
    assert {k for k in before if before[k] != after[k]} == {"blocks/-1_8.json", "blocks/-1_7.json"}
    assert old["forms"] == new["forms"] == 477
    for key, row in new["owners"].items():
        assert {k: v for k, v in row.items() if k != "street_elevation"} == old["owners"][key]
    for name in ("blocks/-1_8.json", "blocks/-1_7.json"):
        assert np.array_equal(triangles(before[name], "roof-membrane"),
                              triangles(after[name], "roof-membrane"))
        for group in after[name]["groups"]:
            assert not group["support"]
            v = triangles(after[name], group["id"])
            assert np.linalg.norm(np.cross(v[:, 1]-v[:, 0], v[:, 2]-v[:, 0]), axis=1).min() > 0


@pytest.mark.parametrize("owner,entry,core,module,windows", [
    ("仙林/教3", "06", "楼梯8", 1, 271),
    ("仙林/教4", "03", "楼梯10", 2, 292),
])
def test_each_canopy_faces_the_registered_entrance_and_cores_align(preview, owner, entry, core, module, windows):
    scene, _, (after, new) = preview
    row = new["owners"][owner]
    receipt = row["street_elevation"]
    assert receipt["stair_count"] == receipt["canopy_count"] == 1
    assert receipt["core_ids"] == [f"{owner}/{i}/{core}" for i in range(1, 6)]
    assert receipt["entrance"] == f"{owner}/entrance/{entry}"
    assert receipt["bay_group"] == module and receipt["windows"] == windows
    assert set(receipt["evidence"]) == {"有证据", "推断"}
    # The canopy fascia is a 6.0 m dark strip, 2.6 m out from the mapped wall.
    v = triangles(after[row["file"]], "stone-dark-grey")
    assert len(v) == 2
    assert v[:, :, 2].min() == pytest.approx(scene.seat(owner) + 3.16)
    assert v[:, :, 2].max() == pytest.approx(scene.seat(owner) + 3.4)
    assert np.linalg.norm(v[0, 1] - v[0, 0]) == pytest.approx(6, abs=.002)
    centre = v.mean(axis=(0, 1))[:2]
    door = scene.polygon(scene.lookup("entrances", receipt["entrance"]))
    assert abs(centre[0]-door.x) < .02
    assert 2.6 < abs(centre[1]-door.y) < 4.1
    assert (centre[1] < door.y) == (entry == "06")

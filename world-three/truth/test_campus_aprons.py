"""A lakeside apron is not a glazed first floor; preserve its exact mass."""
import os
from pathlib import Path

import numpy as np
import pytest

import campus_forms as forms
from south_gate import GateScene, GATE, HALL


def test_apron_bindings_are_specific_to_the_part():
    aprons = forms._external_aprons()
    for suffix in ("78", "79", "83", "84"):
        assert (HALL, f"form/{HALL}/{suffix}") in aprons
    assert (HALL, f"form/{HALL}/入口层") not in aprons


@pytest.mark.skipif(not os.getenv("GATE_PACK"), reason="set pinned world pack")
def test_only_apron_side_finishes_change(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    from build_campus_skeleton import form_layer

    scene = GateScene(Path(os.environ["GATE_PACK"]))
    source = form_layer()
    hosts = {GATE, HALL, "仙林/教1", "仙林/教2", *scene.hosts.values()}

    def write(out, name, data):
        out[name] = data
        return {"file": name}

    def build():
        out = {}
        refs, coverage = forms.campus_chunks(scene, out, write, authored_hosts=hosts,
                                              forms=source, bands="primary", teaching_identity=True)
        return out, refs, coverage

    after, refs, coverage = build()
    monkeypatch.setattr(forms, "_external_aprons", set)
    before, old_refs, old_coverage = build()
    assert refs == old_refs and coverage == old_coverage
    tile = coverage["owners"][HALL]["file"]
    assert {k for k in before if before[k] != after[k]} == {tile}

    def triangles(data, material):
        row, = (r for r in data["groups"] if r["id"] == material)
        xyz = np.asarray(data["positions_enu"]).reshape(-1, 3)
        return xyz[np.asarray(row["indices"]).reshape(-1, 3)]

    old, new = before[tile], after[tile]
    assert all(not group["support"] for group in new["groups"])
    assert {g["id"] for g in new["groups"]} == {forms.CAP, forms.WALL}
    np.testing.assert_array_equal(triangles(new, forms.CAP), triangles(old, forms.CAP))
    glass = triangles(old, forms.GLASS)
    assert set(glass[:, :, 2].flat) == {-17.246, -16.7}
    wall = triangles(new, forms.WALL)
    assert set(wall[:, :, 2].flat) == {-19.5, -18.5, -16.7}

    def area(tris):
        a, b, c = tris.transpose(1, 0, 2)
        return np.linalg.norm(np.cross(b-a, c-a), axis=1).sum() / 2

    assert area(wall) == pytest.approx(area(triangles(old, forms.WALL)) + area(glass))
    # The skirt below lake level is untouched, including the original winding.
    skirt = lambda tris: tris[tris[:, :, 2].max(axis=1) <= -18.5]
    np.testing.assert_array_equal(skirt(wall), skirt(triangles(old, forms.WALL)))

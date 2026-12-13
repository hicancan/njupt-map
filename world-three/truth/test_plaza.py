"""Basin appearance is clipped to the mapped apron, with no new support faces."""
import os
from pathlib import Path

import pytest
from shapely import union_all
from shapely.geometry import Polygon

from compile import ROOT
from plaza import plaza_finishes
from south_gate import GateScene
from src.map.basin_aprons import aprons


@pytest.mark.skipif(not os.getenv("GATE_PACK"), reason="set pinned Gate fixture")
def test_paving_uses_existing_faces_and_preserves_dry_cuts():
    scene = GateScene(Path(os.environ["GATE_PACK"]))
    basin = scene.polygon(scene.lookup("waters", "仙林/waters/003"))
    selected, = aprons(ROOT, scene.layers, scene.local, scene.materials)
    field, crossing, band = plaza_finishes(scene, [selected], basin)
    assert {r["source_id"] for r in (field, crossing, band)} == {selected.key}
    assert [r["pattern"]["size_m"] for r in (field, crossing, band)] == [[.6, .6]] * 3
    assert [r["pattern"]["joint_m"] for r in (field, crossing, band)] == [.008] * 3
    # The pool-south apron has ordinary joints, not a broad longitudinal inlay.
    assert field["inlay"] is crossing["inlay"] is band["inlay"] is None
    assert band["kind"] == "transverse-band" and band["stone_color"] != field["stone_color"]

    def mask(row):
        return union_all([Polygon(r["outer"], r["holes"]) for r in row["rings_en"]])

    for row, (_, source) in zip((field, band), selected.faces, strict=True):
        assert mask(row).equals(source)
        assert mask(row).intersection(basin).area == 0
    assert mask(field).intersection(mask(band)).area == 0
    assert mask(crossing).buffer(.000001).covers(selected.footprint)

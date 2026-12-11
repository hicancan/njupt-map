"""Run in the normal pytest matrix (including Actions); no external game or network."""
from src.map.authored import ROOT
from src.world.audit import audit
from src.world.build import build


def test_generated_campus_matches_every_authored_cell(tmp_path):
    build(ROOT, tmp_path / "world", None)
    report = audit(ROOT, tmp_path / "world/mods/campus", tmp_path / "audit", is_pack=False)
    assert report["cells"] > 0 and report["buildings"] > 0
    assert report["passed"], report

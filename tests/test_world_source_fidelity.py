"""Run in the normal pytest matrix (including Actions); no external game or network."""
from src.map.authored import ROOT
from src.world.audit import audit, read_columns
from src.world.build import build


def test_generated_campus_matches_every_authored_cell(tmp_path):
    build(ROOT, tmp_path / "world", None)
    report = audit(ROOT, tmp_path / "world/mods/campus", tmp_path / "audit", is_pack=False)
    assert report["cells"] > 0 and report["buildings"] > 0
    assert report["passed"], report


    # Photographic witnesses are interior to the hard plaza, not threshold
    # pixels or copied from the compiler's own geometries. A broad gate apron
    # flanked by grass must not pass simply because its two side paths exist.
    header, columns = read_columns(tmp_path / "world/mods/campus", False)
    def surface(east, north):
        return header["surfaces"][columns["surf"][north-header["z0"], east-header["x0"]]]
    assert [surface(x,z) for x,z in ((55,-756), (57,-740), (55,-738))] == ["paving"]*3
    # The synthetic fix "draw a rectangle over the axis" would bury the central
    # water basin and flag lawn, both identifiable in the gate aerial.
    assert surface(57,-812) == "water"
    assert surface(58,-854) == "green"

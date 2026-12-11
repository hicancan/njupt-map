"""Run in the normal pytest matrix (including Actions); no external game or network."""
import json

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

    # Exercise the release build, not the optional road experiment. This
    # covered path inherits the exact shape and envelope of the authored
    # aperture, never the -19 m datum of its enclosing gate building.
    finish = json.loads((tmp_path / "world/mods/campus/finished.json").read_bytes())
    by_column = {(x, z): (y, finish["nodes"][node]) for x, z, y, node in finish["columns"]}
    ox, oz = header["x0"], header["z0"]

    def top(x, z):
        if (x, z) in by_column:
            y, node = by_column[x, z]
            return y - .5 + node[1]/8
        return columns["ground"][z-oz, x-ox] + .5

    for x in (45, 49, 51, 55, 58, 60):
        route = [top(x, z) for z in range(-733, -709)]
        assert max(abs(a-b) for a,b in zip(route, route[1:])) <= .125
        assert max(route)-min(route) <= .25
        assert columns["ground"][-722-oz, x-ox] == -19  # unchanged building datum
        assert columns["top"][-722-oz, x-ox] == -4

    assert not {(57,-812), (63,-850), (100,-720)} & by_column.keys()
    for x,z in by_column:
        assert columns["water"][z-oz, x-ox] == -32768
        assert surface(x, z) not in ("water", "steps")

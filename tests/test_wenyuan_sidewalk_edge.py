import json
import runpy
from pathlib import Path

from shapely.geometry import Point, shape

from src.map.authored import load_layers, origin_of, project_local

ROOT = Path(__file__).resolve().parents[1]
RECIPE = runpy.run_path(str(ROOT / "bindings/campus-exterior/wenyuan/finish_sidewalk_edge.py"))
REPAIRED = {(58, -886), (63, -884), (66, -883), (73, -880), (76, -879)}


def test_witnessed_stone_edge_is_reproducible_and_stays_off_the_driveways():
    names = ("campuses", "waters", "greens", "buildings", "sports", "surfaces", "ways")
    layers = load_layers(ROOT, names=names)
    actual = next(f for f in layers["surfaces"] if f["properties"]["id"] == RECIPE["ID"])
    assert actual == RECIPE["continuation"](ROOT)
    origin = origin_of(layers)

    def local(f):
        return project_local(shape(f["geometry"]), origin)

    stone = local(actual)
    assert stone.is_valid and 6.6 < stone.area < 6.9
    landward, _ = RECIPE["edge"](ROOT)
    assert stone.difference(landward.buffer(.012)).is_empty  # only WGS coordinate rounding
    assert {
        (x, z)
        for x in range(41, 80)
        for z in range(-896, -874)
        if stone.covers(Point(x + .5, z + .5))
    } == REPAIRED
    # One roadward shoulder witness and both driveways must not become stone.
    assert not any(stone.covers(Point(x, z)) for x, z in ((65.5, -885.5), (49.5, -887.5), (70.5, -881.5)))
    for key in ("waters", "greens", "buildings", "sports"):
        assert all(stone.intersection(local(f)).area < .001 for f in layers[key] if f["geometry"])
    styles = json.loads((ROOT / "twin/landscape/ground.json").read_bytes())["ways"]
    for way in layers["ways"]:
        style = styles.get(way["properties"]["kind"])
        if style and way["geometry"]:
            swept = local(way).buffer(style["width_m"] / 2, cap_style="flat")
            assert stone.intersection(swept).area < .03

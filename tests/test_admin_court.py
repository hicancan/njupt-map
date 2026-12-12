"""Bound the evidence-backed Admin paving without moving its approaches."""
import runpy
from pathlib import Path

from shapely.geometry import Point, shape
from src.map.authored import load_layers, origin_of, project_local

ROOT = Path(__file__).resolve().parents[1]
RECIPE = runpy.run_path(str(ROOT/"bindings/campus-exterior/wenyuan/rebuild_admin_court.py"))


def test_admin_court_is_reproducible_and_kept_between_wings():
    layers = load_layers(ROOT, names=("campuses","surfaces","building_forms","waters","greens"))
    authored = next(f for f in layers["surfaces"] if f["properties"]["id"] == RECIPE["SURFACE"])
    assert authored == RECIPE["court"](ROOT)
    origin = origin_of(layers)
    project = lambda f:project_local(shape(f["geometry"]), origin)
    court=project(authored)
    assert court.is_valid and 300 < court.area < 410
    assert court.covers(Point(*RECIPE["CAMERA_XZ"]))
    assert not court.covers(Point(-162.44,-854.15))
    for f in layers["building_forms"]:
        if f["properties"]["building"] == RECIPE["OWNER"]:
            assert court.intersection(project(f)).area < .0025
    assert not any(court.intersection(project(f)).area > .0025 for name in ("waters","greens") for f in layers[name])

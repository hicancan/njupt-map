"""Protect the north promenade crossing independently of the library façade."""
import json
from pathlib import Path

from shapely.geometry import Polygon, shape
from shapely.ops import unary_union
from twinview_compile.forecourt import rail, selected

from src.map.authored import load_layers, origin_of, project_local
from src.map.paving_inlays import panels


ROOT = Path(__file__).resolve().parents[1]


def test_library_joint_stays_between_the_measured_walkways():
    def read(name):
        return json.loads((ROOT / "twin" / name).read_bytes())

    layers = load_layers(ROOT, names=("campuses", "ways", "places", "surfaces", "greens", "waters"))
    origin = origin_of(layers)

    def local(geom):
        return project_local(geom, origin)

    entry, = [x for x in read("landscape/forecourts.json") if x["id"] == "仙林/图书馆/鼎新大道北段"]
    east, west = [rail(selected(layers["ways"], ids, local)) for ids in entry["rails"]]
    ribbon = Polygon(east + west)
    assert ribbon.is_valid
    key = "仙林/surfaces/鼎新大道北段南交叉口"
    crossing, = [local(shape(f["geometry"])) for f in layers["surfaces"] if f["properties"]["id"] == key]
    assert ribbon.buffer(.02).covers(crossing)
    assert not any(crossing.intersects(local(shape(f["geometry"]))) for layer in ("greens", "waters")
                   for f in layers[layer] if f["geometry"])

    stripe, = [s for s in panels(ROOT, layers, local, read("vocabulary/materials.json")) if s.surface == key]
    recipe, = [s for s in read("landscape/paving-inlays.json")["panels"] if s["surface"] == key]
    assert recipe["pitch_m"] == entry["paving_pitch_m"]
    assert recipe["band_m"] == entry["seam_m"]
    assert crossing.covers(stripe.footprint)
    walks = selected(layers["ways"], entry["rails"][0] + entry["rails"][1], local)
    assert stripe.footprint.distance(unary_union(list(walks))) > read("landscape/ground.json")["ways"]["pedestrian"]["width_m"] / 2

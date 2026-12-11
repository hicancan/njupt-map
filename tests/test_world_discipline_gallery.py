"""The open academic gallery is a construction, not a closed building shell."""
from pathlib import Path
import json

from shapely.geometry import shape

from src.map.authored import load_layers, origin_of, project_local
from src.world.landmarks import gallery_subject, gallery_finish
from twinview_compile.building import build, occupied_volumes

ROOT = Path(__file__).resolve().parents[1]
OWNER = "仙林/学科楼长廊"


def test_shared_gallery_spans_retained_path_without_sealing_it():
    ls = load_layers(ROOT, names=("campuses", "ways", "buildings", "building_forms"))
    to_m = lambda geom: project_local(shape(geom), origin_of(ls))
    building = next(f for f in ls["buildings"] if f["properties"]["id"] == OWNER)
    grammar = json.loads((ROOT / "twin/buildings/学科楼长廊.json").read_bytes())
    plan = to_m(building["geometry"])
    route = to_m(next(f["geometry"] for f in ls["ways"]
                      if f["properties"]["id"] == "仙林/way/2347"))
    groups = {}
    for f in ls["building_forms"]:
        q = f["properties"]
        if q["building"] != OWNER:
            continue
        g = to_m(f["geometry"])
        assert g.is_valid
        assert plan.buffer(.02).covers(g)
        groups[q["id"].rsplit("/", 1)[1]] = [(part, q["base"], q["top"])
                                             for part in getattr(g, "geoms", (g,))]
    c = groups["立柱"]
    assert len(c) == 14 and len(groups["靠园侧坐凳"]) == 6
    assert all(g.distance(route) > 1.43 for g, _, _ in c)
    assert plan.intersection(route).length > 21
    assert building["properties"]["min_height_m"] > 3.2
    assert gallery_finish(grammar, building["properties"])
    subjects = gallery_subject(grammar, building["properties"], groups)
    assert all(g.distance(route) > 1.37 for g, _, _ in subjects.supports)
    assert len(subjects.supports) == 32
    forms = [f for items in groups.values() for f in items]
    assert len(occupied_volumes(grammar, forms)) == len(forms)
    twin = build(grammar, building["properties"], forms, {}, [],
                 {k: json.loads((ROOT / f"twin/vocabulary/{k}.json").read_bytes())
                  for k in ("components", "materials")})
    assert {"wood-weathered-dark", "wood-weathered", "paint-colonnade-grey",
            "concrete-light"} <= set(twin.unique)
    assert all(twin.unique[key].positions for key in ("wood-weathered", "paint-colonnade-grey"))

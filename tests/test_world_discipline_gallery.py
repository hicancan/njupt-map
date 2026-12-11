"""The open academic gallery is a construction, not a closed building shell."""
from pathlib import Path
import json
import runpy

import numpy as np
from shapely.geometry import shape

from src.map.authored import load_layers, origin_of, project_local
from src.world.columns import buildings
from src.world.grid import Grid
from src.world.landmarks import gallery_subject, gallery_finish
from twinview_compile.building import build, occupied_volumes

ROOT = Path(__file__).resolve().parents[1]
OWNER = "仙林/学科楼长廊"


def test_gallery_voxel_shell_is_only_the_existing_roof_and_never_the_posts_or_bench():
    layers = load_layers(ROOT, names=("campuses", "buildings", "building_forms"))
    origin = origin_of(layers)
    local = lambda feature: project_local(shape(feature["geometry"]), origin)
    record, = (f for f in layers["buildings"] if f["properties"]["id"] == OWNER)
    forms = [f for f in layers["building_forms"] if f["properties"]["building"] == OWNER]
    roof, = (f for f in forms if f["properties"]["id"].endswith("/顶板"))
    assert len(forms) == 6
    grid = Grid.around(local(record), margin=2)
    roof_mask = grid.mask(local(roof))
    ground = np.linspace(-14.41, -13.85, num=grid.width*grid.height).reshape(grid.shape)
    # Independently recover the previous building datum and projected ground
    # from every source footprint, even though the lower bodies no longer
    # participate in the upper shell's vertical intervals.
    seating = np.logical_or.reduce([grid.mask(local(f)) for f in [record, *forms]])
    expected_ground = ground.copy()
    expected_ground[seating] = np.floor(expected_ground[seating].min())

    owner, base, top, *_ = buildings(ROOT, {"buildings": [record], "building_forms": forms},
                                    grid, local, ground)
    assert np.array_equal(ground, expected_ground)
    assert np.array_equal(owner == 1, roof_mask)
    assert roof_mask.sum() > 95
    assert np.unique(base[roof_mask]).tolist() == [-10]
    assert np.unique(top[roof_mask]).tolist() == [-9]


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
    assert {"granite-grey", "paint-grey", "concrete-light"} <= set(twin.unique)
    assert all(twin.unique[key].positions for key in ("paint-grey", "concrete-light"))


def test_walk_probe_separates_exit_grade_from_missing_telemetry():
    probe = runpy.run_path(str(ROOT / "experiments/discipline-gallery/probe.py"))

    def sample(station, y=-13.5):
        return dict(x=probe["E0"] + probe["UE"]*station - .5,
                    z=probe["N0"] + probe["UN"]*station - .5,
                    y=y, grade_top=y, walkable=True)

    points = [sample(s) for s in range(4, 27, 2)] + [sample(27.1, -14.5)]
    report = probe["walk_report"](points)
    assert not report["issues"]  # the destination step lower is outside the scoped gallery
    assert report["gallery_samples"] == 12 and report["exit_samples"] == 1
    jumped = probe["walk_report"]([sample(4), sample(16.725), sample(32.379,-14.5)])
    assert jumped["issues"] == ["incomplete telemetry inside the gallery"]
    assert jumped["max_progress_gap_m"] > 15
    points[2] = sample(8, -14.5)
    obstructed = probe["walk_report"](points)
    assert obstructed["issues"] == ["unsupported or off-axis sample inside the gallery"]

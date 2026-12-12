"""The pale lane must reach the dry bridge approach, not die at the asphalt bend."""
import json

from shapely.geometry import LineString, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.paving_inlays import panels


def test_roundhall_shoulder_and_tree_court_have_distinct_carriers():
    layers = load_layers(names=("campuses", "places", "surfaces", "greens", "waters", "buildings"))
    origin = origin_of(layers)

    def local(geometry):
        return project_local(geometry, origin)

    court, = (local(shape(f["geometry"])) for f in layers["surfaces"]
              if f["properties"]["id"] == "仙林/surfaces/圆楼南侧至西桥头")
    assert court.is_valid
    # The new surface is the dry shore, not a second bridge. Route
    # coordinates in the walk harness refer to node centres, 0.5 m off map xy.
    route = LineString([(x+.5, z+.5) for x, z in (
        (78.5, -773), (90, -771), (103, -770), (116, -767), (124, -765), (137, -761)
    )])
    assert court.covers(route.buffer(.30))
    for key in ("greens", "waters", "buildings"):
        assert all(court.disjoint(local(shape(f["geometry"])))
                   for f in layers[key] if f["geometry"])

    trees = json.loads((ROOT/"twin/landscape/trees.geojson").read_bytes())["features"]
    stems = [local(shape(f["geometry"])) for f in trees
             if f["properties"]["id"].startswith("仙林/圆楼南/树位/")]
    assert len(stems) >= 5
    assert all(court.distance(p) > 1 for p in stems)

    mats = json.loads((ROOT/"twin/vocabulary/materials.json").read_bytes())
    grid, = (p for p in panels(ROOT, layers, local, mats)
             if p.key == "仙林/圆楼南/树列间方石带")
    assert court.covers(grid.footprint)
    assert grid.footprint.disjoint(route)

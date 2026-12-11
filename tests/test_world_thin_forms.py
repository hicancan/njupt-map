import numpy as np
from shapely.geometry import box, mapping, shape
from src.world.columns import buildings
from src.world.grid import Grid


def test_positive_elevated_slab_does_not_round_to_air(tmp_path):
    vocabulary = tmp_path / "twin/vocabulary"
    vocabulary.mkdir(parents=True)
    (vocabulary / "materials.json").write_text("{}")
    outline = mapping(box(0, 0, 2, 1))
    layers = {"buildings": [{"geometry":outline, "properties":{"id":"test/span"}}],
              "building_forms":[{"geometry":outline, "properties":{
                  "building":"test/span", "base":12.65, "top":13.29}}]}
    ids, base, top, *_ = buildings(tmp_path, layers, Grid(0,0,2,1),
                                  lambda f: shape(f["geometry"]), np.full((1,2),-19.0))
    # g+1=-18; the 0.64 m skybridge survives at y=-5 in both columns.
    assert ids.tolist() == [[1,1]]
    assert base.tolist() == [[-5,-5]]
    assert top.tolist() == [[-4,-4]]


def test_caps_join_touching_same_building_spans_without_filling_clearance(tmp_path):
    vocabulary = tmp_path / "twin/vocabulary"
    vocabulary.mkdir(parents=True)
    (vocabulary / "materials.json").write_text("{}")

    def footprint(left, right):
        return mapping(box(left, 0, right, 1))

    def form(owner, left, right, base, top):
        return {"geometry": footprint(left, right),
                "properties": {"building": owner, "base": base, "top": top}}

    layers = {
        "buildings": [{"geometry": footprint(0, 4), "properties": {"id": "test/span"}},
                      {"geometry": footprint(3, 4), "properties": {"id": "test/neighbour"}}],
        "building_forms": [
            form("test/span", 0, 4, 8, 8.2),          # cap continuous across the entire span
            form("test/span", 0, 2, 4, 8),            # touches cap, but leaves clearance on its right
            form("test/span", 0, 1, 0, 4),            # reaches ground through the touching middle span
            form("test/span", 2, 3, 0, 3.2),          # separate lower mass; must not erase the gap
            form("test/neighbour", 3, 4, 0, 8),       # never joins a different building
        ],
    }
    grid = Grid(0, 0, 4, 1)
    for forms in (layers["building_forms"], layers["building_forms"][::-1]):
        ids, base, top, *_ = buildings(tmp_path, {**layers, "building_forms": forms}, grid,
                                      lambda f: shape(f["geometry"]), np.full(grid.shape, -1.0))
        assert ids.tolist() == [[1, 1, 1, 1]]
        assert base.tolist() == [[0, 4, 8, 8]]
        assert top.tolist() == [[9, 9, 9, 9]]

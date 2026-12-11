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

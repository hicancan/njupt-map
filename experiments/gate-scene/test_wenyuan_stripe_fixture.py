from io import BytesIO
from pathlib import Path
import runpy

import numpy as np
from PIL import Image
from shapely import box
import pytest

RECIPE = runpy.run_path(str(Path(__file__).with_name("export_wenyuan_stripe_fixture.py")))


def test_partial_mask_uses_world_uv_not_box_or_positive_coordinate_local_uv():
    # Both cross a real node seam. A negative-z test also catches vertical flip.
    line = box(-.20, -5.30, .35, -5.06)
    left, right = [
        np.asarray(Image.open(BytesIO(RECIPE["paint_rgba"](line, x, -6, (239,238,227)))))[:,:,3]
        for x in (-1,0)
    ]
    assert np.array_equal(left[:,-1], right[:,0])
    assert left[:24,:].any() and not left[24:,:].any()
    assert left[:,:49].sum() == right[:,24:].sum() == 0
    assert RECIPE["paint_rgba"](line, 0, -5, (239,238,227)) is None


def test_support_is_a_complete_solid_same_host_with_no_second_layer():
    method = RECIPE["tick_height_parts"]
    grid = {}
    boxes = method([[0,0,4,8,32],[4,0,8,8,36]],(23,-906),-16,-16.5,-16,grid)
    assert boxes == [[-.5,-.5,-.5,0.,0.,.5],[0.,-.5,-.5,.5,.0625,.5]]
    assert np.all(grid[(23,-906)][:4]==-16) and np.all(grid[(23,-906)][4:]==-15.9375)
    with pytest.raises(AssertionError):
        method([[0,0,4,8,32]],(23,-906),-16,-16.5,-16,{})
    with pytest.raises(AssertionError):
        method([[0,0,8,8,32],[4,0,8,8,36]],(23,-906),-16,-16.5,-16,{})
    with pytest.raises(AssertionError):
        method([[0,0,8,8,68]],(23,-906),-16,-16.5,-16,{})

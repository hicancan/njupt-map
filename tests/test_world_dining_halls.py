"""West entry placement and the actual Luanti collision contract."""
from copy import deepcopy
import json

import numpy as np
import pytest
from shapely.geometry import LineString, box, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.dining_halls import dining_halls, furnish
from src.world.dining_halls import body_cells


@pytest.fixture(scope="module")
def hall():
    origin = origin_of(load_layers(ROOT, ("campuses",)))
    colours, halls = dining_halls(ROOT, origin)
    h, = [h for h in halls if h.entrance == "仙林/一食堂/entrance/01"]
    assert h.building == "仙林/一食堂"
    assert all(key in colours for key,_,_ in h.elements)
    return h


def test_counter_on_approach_with_open_pickup_slot(hall):
    # The front slab, upper glazing and separate strip lights must all be present.
    counter, = [p for m,p,_ in hall.elements if m == "counter"]
    panes = [p for m,p,_ in hall.elements if m == "pane"]
    assert panes and min(p[:,2].min() for p in panes) - counter[:,2].max() > .5
    np.testing.assert_allclose(counter[:,:2].mean(axis=0), hall.plan(0,12.35))
    assert all(0 <= p[:,2].min() and p[:,2].max() <= 3 for _,p,_ in hall.elements)
    assert any(m == "lamp" and light == 14 for m,_,light in hall.elements)


def test_real_boxes_leave_clear_corridor_on_slab(hall):
    cells = body_cells(hall, -16)  # First slab centre -16, walkable top -15.5.
    axis = LineString([hall.plan(0,0), hall.plan(0,10.4)])
    assert cells and min(y for x,y,z in cells) == -15
    for (x,y,z), bounds in cells.items():
        for a,b,c,d,e,f in bounds if isinstance(bounds[0], list) else [bounds]:
            assert -.5 <= a < d <= .5 and -.5 <= b < e <= .5 and -.5 <= c < f <= .5
            # Convert the Luanti (voxel centre) convention back to map metres.
            assert axis.distance(box(x+.5+a,z+.5+c,x+.5+d,z+.5+f)) >= 1.2
            if y > -15:
                assert (x,y-1,z) in cells


def test_furniture_protruding_into_aisle_fails_build(hall):
    changed = deepcopy(hall)
    changed.solid(0,5,.4,.4,1.5)
    with pytest.raises(ValueError, match="blocked dining aisle"):
        body_cells(changed, -16)


def test_outward_entrance_rejected():
    layers = load_layers(ROOT, ("campuses", "entrances", "buildings"))
    origin = origin_of(layers)
    spec = next(s for s in json.loads((ROOT/"twin/landscape/dining-halls.json").read_bytes())["halls"]
                if s["entrance"] == "仙林/一食堂/entrance/01")
    door = next(e for e in layers["entrances"] if e["properties"]["id"] == spec["entrance"])
    building = next(b for b in layers["buildings"] if b["properties"]["id"] == door["properties"]["parent"])
    spec["inward_grid_deg"] += 180
    with pytest.raises(ValueError, match="outside its building"):
        furnish(spec, door, origin, project_local(shape(building["geometry"]), origin))


def test_reveal_is_local_to_mapped_dry_first_storey_door_and_splits_the_drop(hall):
    from src.world.dining_halls import hall_portal
    from src.world.format import MISSING

    # Centred on the mapped /01 cell; this is the packed, oblique voxel wall.
    rows = np.zeros((7, 7), dtype=int)
    rows[:, 4:] = 1
    rows[4:, 3] = 1
    fields = dict(building=rows, water=np.full_like(rows, MISSING),
                  ground=np.full_like(rows, -17), top=np.full_like(rows, -3))
    header = dict(x0=230, z0=-557, w=7, h=7, building_ids=["", hall.building],
                  doors=[[233, -554]])

    def derive(landing=-15., taken=()):
        return hall_portal(hall, header, fields, np.full_like(rows, -16),
                           lambda pos: False, taken, -16, {(233, -554): landing})

    assert derive() == [[233, -553, 1, .25], [234, -555, 1, .25], [234, -554, 1, .25]]
    assert -12.5 - (-15.) == hall.opening_m[1]
    with pytest.raises(ValueError, match="landing"):
        derive(-14.875)
    with pytest.raises(ValueError, match="occupied"):
        derive(taken={(234, -13, -554)})
    fields["water"][3, 4] = -15
    with pytest.raises(ValueError, match="wet"):
        derive()
    header["doors"] = []
    with pytest.raises(ValueError, match="mapped door"):
        derive()

"""Independent round-trip and placement checks for the optional visual/collision data."""
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest
from shapely.geometry import shape

from src.map.authored import load_layers, origin_of, project_local
from src.world.columns import LAYERS
from src.world.landmarks import building_subjects, landscape_subjects, write_obj
from src.world.tools.landmark_sheet import emitted


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def source():
    layers = load_layers(ROOT, names=LAYERS)
    def local(g):
        return project_local(g, origin)
    origin = origin_of(layers)
    vocab = {k: json.loads((ROOT/f"twin/vocabulary/{k}.json").read_bytes())
             for k in ("materials", "components")}
    return layers, local, vocab


def test_all_authored_outlines_are_attached_once(source):
    subjects = list(building_subjects(ROOT, *source))
    attached = [s.name.removeprefix("glyph/") for s in subjects if s.name.startswith("glyph/")]
    expected = [p.stem for p in (ROOT/"twin/vocabulary/glyphs").glob("*.json")]
    assert sorted(attached) == sorted(expected)
    for gate in (s for s in subjects if s.name.startswith("colonnade/")):
        # A complete overhead slab without legs still passes a top-down comparison.
        # The native side view must include the mapped shafts underneath that slab.
        shafts = [poly for poly, low, high in gate.supports if low == 0 and high > 2]
        assert shafts
        xyz = np.concatenate([a for _, a in gate.surfaces])
        assert xyz[:,2].min() == 0
    for s in subjects:
        if not s.name.startswith("glyph/"):
            continue
        spec = json.loads((ROOT/f"twin/vocabulary/glyphs/{s.name[6:]}.json").read_bytes())
        (mat, xyz), = s.surfaces
        assert mat == spec["material"]
        assert np.ptp(xyz[:,2]) == pytest.approx(spec["height_m"], abs=.0001)
        # The extruded front area equals the source outline minus its counters.
        from shapely.geometry import Polygon
        area = sum(Polygon(p["outer"], p["holes"]).area
                   for glyph in spec["glyphs"] for p in glyph["polygons"])*spec["height_m"]**2
        p = xyz.reshape(-1,3,3)
        v = np.cross(p[:,1]-p[:,0], p[:,2]-p[:,0])/2
        normal = v[0]/np.linalg.norm(v[0])
        assert np.maximum(0, v @ normal).sum() == pytest.approx(area, abs=.0001)


def test_obj_orientation_survives_luanti_x_flip(tmp_path):
    pos = [-5, 3, 10]
    src = np.array([[1.25, 2, 4.1], [0, 1.5, 2.5], [-1, 1, 0]])
    (tmp_path/"models").mkdir()
    assert write_obj(tmp_path/"models/test.obj", {"m":[src]}, pos, ["m"]) == 1
    (returned, color), = emitted(tmp_path, {"parts":[{"pos":pos, "model":"test"}]}, Image.new("RGB", (16,16), "#639afb"))
    np.testing.assert_allclose(returned, src)
    assert color == (99,154,251)


def test_gate_passages_have_clear_centres(source):
    layers, local, vocab = source
    entries = json.loads((ROOT/"twin/landscape/gates.json").read_bytes())
    sources = list(landscape_subjects(ROOT, layers, local, vocab))
    points = {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers["places"]}
    ways = {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers["ways"] if f["geometry"]}
    for e in entries:
        solids = [b for item in sources if item.name.startswith("gate/"+e["place"]+"/") for b in item.blocks]
        assert len(solids) == 2
        line = ways[e["approach_way"]]
        mid = line.interpolate(line.project(points[e["place"]]))
        for x, z, yaw, offset, depth, width, _, _ in solids:
            cross = (mid.x - x)*np.cos(yaw)+(mid.y - z)*np.sin(yaw)-offset
            assert abs(cross)-width/2 > 2  # 4 m clear centred corridor
    lawn = [s for s in sources if s.name.startswith("site/")]
    assert lawn and all({m for m,_ in s.surfaces} == {"tile-white","lacquer-vermilion"} for s in lawn)


def test_hosts_reserve_joined_shells_authored_plates_and_stairs(tmp_path):
    from src.world.grid import Grid
    from src.world.interiors import reserve_hosts
    import zstandard
    source = bytes([0, 3, 2 | 128, 0])
    (tmp_path/"interiors.bin").write_bytes(zstandard.ZstdCompressor().compress(source))
    interior = {
        "levels": [{"x":-1, "z":-2, "w":2, "h":2, "y":5, "height":4, "offset":0}],
        "bases": [[-2,-1,0,4]],
        "flights": [{"x":3, "z":4, "y":1, "rise":2, "dx":1, "dz":0}],
    }
    nominal = np.full((2,2),7,dtype="<i2")
    shell, reserved = reserve_hosts(tmp_path, interior, Grid(-1,-2,2,2), nominal)
    np.testing.assert_array_equal(shell, [[4,4],[7,7]])
    assert np.all(nominal == 7)
    assert reserved((0,6,-2))            # occupied partition
    assert reserved((-1,8,-1))           # protected roof on a supported room
    assert not reserved((-1,6,-2))       # untouched neighboring cell
    assert reserved((4,5,4))             # stair headroom
    assert not reserved((4,6,4))


def test_west_dining_canopy_is_cantilevered_from_the_mapped_door(source):
    from shapely.geometry import MultiPoint

    layers, local, _ = source
    door = next(local(shape(e["geometry"])) for e in layers["entrances"]
                if e["properties"]["id"] == "仙林/一食堂/entrance/01")
    wall = next(local(shape(f["geometry"])) for f in layers["building_forms"]
                if f["properties"]["id"] == "form/仙林/一食堂/0")
    # Do not promote other entrances with posts to non-colliding trim.
    roof, = (s for s in building_subjects(ROOT, *source) if s.name == "canopy/仙林/一食堂")
    assert roof.owner == "仙林/一食堂" and roof.entry_attachment
    assert not (roof.blocks or roof.supports)
    for material, xyz in roof.surfaces:
        assert material == "lacquer-vermilion"
        assert xyz[:, 2].min() >= 3
        plate = MultiPoint(xyz[:, :2]).convex_hull
        assert plate.distance(door) < .01
        assert plate.intersection(wall).area < .01
        assert plate.centroid.x < door.x


def test_dining_sign_fits_the_underside_and_bears_on_the_fascia(source):
    # Check the assembled solids, not the authored numbers. A shifted entrance
    # or a yaw reversal must not leave the lettering floating in front of the sign.
    items = {s.name: s for s in building_subjects(ROOT, *source)}
    roof = items["canopy/仙林/一食堂"]
    sign = items["glyph/dining-one-entry"]
    assert sign.entry_attachment
    ((_, letters),) = sign.surfaces
    a, b, c = letters[:3]
    normal = np.cross(b - a, c - a)
    normal /= np.linalg.norm(normal)
    assert normal[0] < -.9 and abs(normal[2]) < 1e-6
    along = np.array([-normal[1], normal[0], 0])
    faces = [xyz for _, xyz in roof.surfaces]
    plate = min(faces, key=lambda xyz: xyz[:, 2].min())
    assert -0.002 <= (letters @ normal).min() - (plate @ normal).max() <= 0
    for axis in (along, np.array([0, 0, 1])):
        assert (plate @ axis).min() + .20 < (letters @ axis).min()
        assert (plate @ axis).max() - .20 > (letters @ axis).max()
    assert any(abs(plate[:, 2].max() - xyz[:, 2].min()) < .001 for xyz in faces)
    glyph = json.loads((ROOT / "twin/vocabulary/glyphs/dining-one-entry.json").read_bytes())
    assert glyph["text"] == "第一食堂"


def test_dining_cantilever_clears_the_actual_raised_landing(source):
    roof = next(s for s in building_subjects(ROOT, *source) if s.name == "canopy/仙林/一食堂")
    profile = json.loads((ROOT / "twin/landscape/entry-steps/dining-one-west.json").read_bytes())
    # Exterior finished grade at /01 is one metre above the modal building ground.
    landing = 1 + profile["rises"] * profile["rise_m"]
    assert min(a[:, 2].min() for _, a in roof.surfaces) - landing == pytest.approx(2.75)


def test_dining_soffit_lamps_reach_the_canopy_and_leave_the_sign_clear(source):
    """The oblique reveal moves outward when seated, but the canopy does not."""
    from shapely.geometry import MultiPoint
    from src.world.landmarks import portico_subjects

    layers, local, vocab = source
    relief, = [s for s in portico_subjects(ROOT, layers, local, vocab["materials"])
               if s.name == "portico/仙林/一食堂/西口玻璃砖"]
    canopy = next(s for s in building_subjects(ROOT, *source) if s.name == "canopy/仙林/一食堂")
    fascia, lower, _ = sorted((xyz for _, xyz in canopy.surfaces), key=lambda a: a[:, 2].min())
    underside = lower[:, 2].min()
    slab = MultiPoint(lower[:, :2]).convex_hull
    board = MultiPoint(fascia[:, :2]).convex_hull
    metal = dict(relief.surfaces)["alu-grey"].reshape(-1, 36, 3)
    mounts = [part for part in metal if part[:, 2].min() < underside < part[:, 2].max()]
    assert mounts
    for mount in mounts:
        footprint = MultiPoint(mount[:, :2]).convex_hull
        assert slab.contains(footprint) and board.disjoint(footprint)

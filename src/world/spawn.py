"""The verified world entry point, independently of the South Gate map place."""
import json
from math import floor

from .format import SURFACES, MISSING, read_planes

# Native (48, -829), on the west asphalt lane before the basin.
# The compiled contract remains X/Z *cell centres*, not native node coordinates.
WEST_APPROACH_SPAWN_XZ = (48.5, -828.5)
ENTRY_SURFACES = frozenset({"asphalt", "path", "paving"})


def west_approach_indices(grid, surface, water, building):
    """Fail closed if the reviewed approach has changed; don't move the place."""
    x, z = WEST_APPROACH_SPAWN_XZ
    i, j = floor(x) - grid.x0, floor(z) - grid.z0
    if not (0 <= i < grid.width and 0 <= j < grid.height):
        raise ValueError("west approach spawn is outside the campus raster")
    if ((grid.xs[i], grid.zs[j]) != (x, z)
            or SURFACES[int(surface[j, i])] not in ENTRY_SURFACES
            or int(water[j, i]) != MISSING or int(building[j, i])):
        raise ValueError("west approach spawn lost its dry, unoccupied pavement")
    return j, i


def require_open_spawn(mod, meta):
    """Recheck edited surfaces and attachments after the final overlays exist.

    The stock bridge accepts a regular floor and four air nodes immediately
    above it; even a non-colliding mesh anchor in that column blocks go-home.
    """
    x, z = (floor(v) for v in meta["spawn"])
    plane = read_planes(mod / "campus.bin", meta["w"], meta["h"])
    ground = int(plane["ground"][z - meta["z0"], x - meta["x0"]])
    def read(name):
        return json.loads((mod / name).read_bytes())
    if any(a == x and b == z for a, b, _, _ in read("finished.json")["columns"]):
        raise ValueError("west approach spawn requires a regular pavement node")
    lm = read("landmarks.json")
    def occupied(pos):
        a, y, b = pos
        return a == x and b == z and ground <= y <= ground + 4
    blocked = (
        *(p for name in ("solid", "covered") for p in lm.get(name, [])),
        *(p for p, _ in lm.get("shaped", [])),
        *(p["pos"] for s in lm["subjects"] for p in s["parts"]),
    )
    if any(map(occupied, blocked)):
        raise ValueError("west approach spawn lost its bridge entry clearance")

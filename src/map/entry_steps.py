"""Source-space entrance stairs shared by world renderers.

An authored staircase starts at a mapped door and grows outward over its
own mapped paved forecourt. Never promote adjacent grass to a walk surface.
"""

from dataclasses import dataclass
import json
from math import ceil, cos, isfinite, radians, sin

from shapely.geometry import Point, shape


@dataclass(frozen=True)
class EntrySteps:
    entrance: str
    door: Point
    pad: object
    bearing_deg: float
    width_m: float
    depth_m: float
    back_m: float
    rises: int
    run_m: float
    rise_m: float
    tread: str
    face: str
    edge_m: float

    def local(self, x, north):
        """Return absolute transverse offset and signed outward distance."""
        a = radians(self.bearing_deg)
        dx, dz = x - self.door.x, north - self.door.y
        return abs(dx * cos(a) - dz * sin(a)), dx * sin(a) + dz * cos(a)

    def height(self, x, north):
        w, d = self.local(x, north)
        if w > self.width_m / 2 or not -self.back_m <= d < self.depth_m:
            return 0.0
        return min(self.rises, ceil((self.depth_m - d) / self.run_m)) * self.rise_m


def entry_steps(root, layers, local):
    doors, pads = (
        {f["properties"]["id"]: f for f in layers[name]} for name in ("entrances", "surfaces")
    )
    used = set()
    for f in sorted((root / "twin/landscape/entry-steps").glob("*.json")):
        d = json.loads(f.read_bytes())
        key = d["entrance"]
        if key in used or key not in doors or d["apron"] not in pads:
            raise ValueError(f"{key}: missing or duplicate entry, or missing apron")
        used.add(key)
        door = local(shape(doors[key]["geometry"]))
        pad = local(shape(pads[d["apron"]]["geometry"]))
        if door.geom_type != "Point" or not pad.is_valid or pad.distance(door) > 0.5:
            raise ValueError(f"{key}: entry is not at its mapped forecourt")
        s = EntrySteps(
            key,
            door,
            pad,
            d["bearing_deg"],
            d["width_m"],
            d["depth_m"],
            d.get("back_m", 0.0),
            d["rises"],
            d["run_m"],
            d["rise_m"],
            d["tread"],
            d["face"],
            d.get("edge_m", 0.0),
        )
        dims = (s.width_m, s.depth_m, s.back_m, s.rise_m, s.run_m, s.bearing_deg, s.edge_m)
        if not (
            all(type(v) in (float, int) and isfinite(v) for v in dims)
            and 0 <= s.bearing_deg < 360
            and 2 <= s.width_m <= 32
            and 0 <= s.edge_m <= 5
            and 0 <= s.back_m <= 1.5
            and type(s.rises) is int
            and 1 <= s.rises <= 6
            and 1 <= s.run_m <= 3
            and 0 < s.rise_m <= 0.25
            and s.rises * s.run_m <= s.depth_m <= 15
        ):
            raise ValueError(f"{key}: invalid step shape")
        yield s

"""Authored threshold relief on an existing wall, in metres, not raster cutouts."""
from dataclasses import dataclass
import json
import math

from shapely.geometry import LineString, shape
from twinview_compile.entry_transitions import Basis
from twinview_compile.mesh import Part


@dataclass(frozen=True)
class Portico:
    key: str
    owner: str
    parts: dict
    wall: float
    frame: Basis
    upper_attachment: bool = False


def dimensions(piece):
    """Return screen-right, outward, height ranges of each authored part."""
    bounds = piece["bounds_m"]
    count, *delta = piece.get("repeat", [1, 0, 0, 0])
    if (type(count) is not int or not 1 <= count <= 64 or len(delta) != 3 or len(bounds) != 6
            or not all(math.isfinite(x) for x in (*bounds, *delta))
            or any(a >= b for a, b in zip(bounds[:3], bounds[3:], strict=True))):
        raise ValueError("invalid portico dimensions")
    for i in range(count):
        yield [x + i * d for x, d in zip(bounds, delta * 2, strict=True)]


def assemble(spec, door, wall, materials):
    """Use the entrance as the lateral origin; seat depth on its structural form."""
    frame = Basis.for_facing(spec["facing"])
    anchor = -(door.x * frame.v[0] + door.y * frame.v[1])
    plane = frame.bounds(wall)[0]
    if not 0 <= wall.distance(door) < 1.5:
        raise ValueError("portico door not on selected wall")
    mats = {}
    for group in spec["groups"]:
        for member in group["members"]:
            mat = member["material"]
            if mat not in materials:
                raise ValueError("unknown portico material: " + mat)
            part = mats.setdefault(mat, Part(mat))
            for r0, d0, h0, r1, d1, h1 in dimensions(member):
                if (not -.1 <= d0 < d1 <= 4.5 or h0 < 0 or h1 > spec["limit_m"]
                        or (d1 > .23 and h0 < spec["landing_m"] + 2.5)):
                    raise ValueError("portico crosses walking clearance or shell limits")
                left, right = -(anchor+r1), -(anchor+r0)
                bearing = LineString([frame.xy(plane+.03, v) for v in (left, right)])
                if not wall.covers(bearing):
                    raise ValueError("portico not backed by the selected wall")
                frame.slab(part, plane-d1, left, h0, plane-d0, right, h1, underside=True)
    if not mats or len(mats) > 6:
        raise ValueError("portico requires one to six shared finishes")
    upper = spec.get("upper_attachment", False)
    if type(upper) is not bool:
        raise ValueError("upper_attachment must be boolean")
    return Portico(spec["id"], spec["building"], mats, plane, frame, upper)


def porticos(root, layers, local, materials):
    for path in sorted((root / "twin/landscape/porticos").glob("*.json")):
        spec = json.loads(path.read_bytes())

        def feature(layer, key, owner):
            f, = [f for f in layers[layer] if f["properties"]["id"] == spec[key]]
            if f["properties"][owner] != spec["building"]:
                raise ValueError("foreign portico support")
            return f["properties"], local(shape(f["geometry"]))

        _, door = feature("entrances", "entrance", "parent")
        fields, wall = feature("building_forms", "form", "building")
        if fields["base"] or not 0 < spec["limit_m"] <= fields["top"]:
            raise ValueError("portico requires a street-level host")
        yield assemble(spec, door, wall, materials)

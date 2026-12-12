"""Raised, single-band stone screens on an existing mapped hall wall."""
import json
import math

from shapely.geometry import LineString, Polygon, box, shape
from twinview_compile import building, public_halls


def screens(root, layers, local, ids, grid, planes, shell_bases):
    forms = {f["properties"]["id"]: f for f in layers["building_forms"]}
    for path in sorted((root / "twin/buildings").glob("*.json")):
        grammar = json.loads(path.read_bytes())
        for spec in grammar.get("public_hall_details", ()):
            # Multi-floor ground-level screens need a doorway/veil pass, not an overlay.
            if spec["kind"] != "stone-screen" or spec["grid"][1] != 1 or spec["sill_m"] < 3:
                continue
            row = forms[spec["source_form"]]
            props = row["properties"]
            owner = grammar["id"]
            if props["building"] != owner:
                raise ValueError("screen cannot borrow another hall's backing")
            geometry = local(shape(row["geometry"]))
            host = max(getattr(geometry, "geoms", (geometry,)), key=lambda p: p.area)
            out = building.Built(owner)
            public_halls.stone_screen(out, spec, [(host, props["base"], props["top"])])
            frame = public_halls.front_plane(host, spec)
            low = props["base"] + spec["sill_m"]
            high = props["top"] - spec["head_setback_m"]
            half = spec["width_m"] / 2
            check_seat(host, frame, half, low, high, spec["projection_m"],
                       ids.index(owner), grid, planes, shell_bases)
            # Absorb the sub-cell offset between survey and raster with a continuous
            # recessed return, tucked inside the existing stone joint backing/glass.
            frame.add(out, "granite-grey", -half+.02, -.7, low+.02, half-.02, .08, high-.02)
            yield owner, spec["source_form"], out.unique


def check_seat(host, frame, half, low, high, depth, owner, grid, planes, shell_bases):
    def edge(d):
        return [(frame.x + s*frame.tx + d*frame.nx, frame.y + s*frame.ty + d*frame.ny)
                for s in (-half, half)]

    back = LineString(edge(-.7))
    if not host.covers(back):
        raise ValueError("continuous mapped backing required within 70 cm")
    levels = set(planes["ground"][planes["building"] == owner])
    if len(levels) != 1:
        raise ValueError("screen needs a single packed seat")
    datum = int(levels.pop()) + 1
    front = Polygon(edge(.05) + edge(depth)[::-1])
    x0, z0, x1, z1 = back.union(front).bounds
    for x in range(math.floor(x0), math.ceil(x1)):
        for z in range(math.floor(z0), math.ceil(z1)):
            tile = box(x, z, x+1, z+1)
            j, i = z - grid.z0, x - grid.x0
            if not (0 <= j < grid.height and 0 <= i < grid.width):
                raise ValueError("screen outside packed grid")
            ident, bottom, top = planes["building"][j, i], shell_bases[j, i], planes["top"][j, i]
            if back.intersection(tile).length and not (
                    ident == owner and bottom <= datum + low and top >= datum + high):
                raise ValueError("screen would hang off the packed hall")
            if front.intersection(tile).area and (
                    datum + low < planes["ground"][j, i] + 1 + 2.5 or
                    (ident and top > datum + low and bottom < datum + high)):
                raise ValueError("screen intersects the courtyard or its walking clearance")

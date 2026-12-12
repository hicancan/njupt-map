"""Closed street elevations in campus metres; no tenant or doorway inference."""
from dataclasses import dataclass
import json
from math import isfinite

from shapely import union_all
from shapely.geometry import Point, box, shape
from twinview_compile.mesh import Part, flat, rings, walls

from .storey_levels import storey_layout


@dataclass(frozen=True)
class Shopfront:
    name: str
    plan: object
    surfaces: dict
    volumes: tuple
    uv_m: dict


def _render(row, apron, backdrop, height, materials):
    runs = row["west_runs_m"]
    palette = row["materials"]
    if (not runs or set(palette) != {"base", "return", "edge", "screen", "roof"}
            or not set(palette.values()) <= set(materials)):
        raise ValueError("invalid shopfront runs or finishes")
    profile = row["section_m"]
    sill, inset, head, edge = (profile[k] for k in ("base", "reveal", "head", "edge"))
    if not (all(isfinite(n) for n in (sill, inset, head, edge, height))
            and 0 < inset < 1 and 0 < edge < sill < height-head < height-edge):
        raise ValueError("invalid shopfront section")

    # Runs are metre-grid returns along an oblique kerb, *not* lease boundaries.
    # The pavement's last column stays free even at every turn in the wall.
    previous = None
    for south, north, west, east in runs:
        if (not all(type(n) is int for n in (south, north, west, east))
                or not south < north or not west+1 < east
                or (previous is not None and south != previous)):
            raise ValueError("invalid shopfront stations")
        for n in range(south, north):
            if not apron.covers(Point(west-.5, n+.5)) or apron.covers(Point(west+.5, n+.5)):
                raise ValueError("shopfront does not follow its mapped paving edge")
        previous = north

    def strips(offset):
        return [box(w+offset, s, e, n) for s, n, w, e in runs]

    body, recess = strips(0), strips(inset)
    plan, inner = union_all(body), union_all(recess)
    if (any(p.geom_type != "Polygon" or p.interiors for p in (plan, inner))
            or not plan.disjoint(backdrop)):
        raise ValueError("shopfront must be continuous and outside the dormitory")
    parts = {key: Part(key) for key in palette.values()}
    def part(role):
        return parts[palette[role]]

    volumes = []
    lintel = height-head
    for group, low, high in ((body, 0, sill), (recess, sill, lintel), (body, lintel, height)):
        volumes.extend((p, low, high) for p in group)
    walls(part("base"), plan, 0, sill)
    walls(part("return"), plan, lintel, height-edge, occlude_foot=False)
    walls(part("edge"), plan, height-edge, height, occlude_foot=False)
    # The recessed strip is opaque from the street. No through opening,
    # guessed mullion rhythm, shop divisions or glass on the end walls.
    for i, (s, n, w, e) in enumerate(runs):
        front = w+inset
        lip = box(w, s, front, n)
        flat(part("edge"), lip, sill)
        flat(part("return"), lip, lintel, up=False)
        flat(part("roof"), body[i], height)
        part("screen").quad((front,n,sill), (front,s,sill), (front,s,lintel), (front,n,lintel),
                            (0,sill), (n-s,sill), (n-s,lintel), (0,lintel))
    # Only the exposed opaque returns and the back remain; never draw inside seams.
    for _, ring in rings(inner):
        for (x,y),(u,v) in zip(ring, ring[1:]):
            if v < y:  # west-facing segment already closed by the screen
                continue
            length = abs(x-u) + abs(y-v)
            part("return").quad((x,y,sill), (u,v,sill), (u,v,lintel), (x,y,lintel),
                                (0,sill), (length,sill), (length,lintel), (0,lintel))
    return Shopfront(row["id"], plan, {m:p.positions for m,p in parts.items()}, tuple(volumes),
                     {m:p.uvs for m,p in parts.items()})


def shopfronts(root, layers, local, materials):
    src = root / "twin/landscape/shopfronts.json"
    if not src.is_file():
        return
    spec = json.loads(src.read_bytes())
    if spec["format"] != "map-shopfronts/1":
        raise ValueError("unknown shopfront format")
    def lookup(layer, key):
        found, = (f for f in layers[layer] if f["properties"]["id"] == key)
        return found

    for row in spec["rows"]:
        apron = lookup("surfaces", row["apron"])
        shell = lookup("building_forms", row["backdrop"])
        owner = lookup("buildings", shell["properties"]["building"])["properties"]
        height = storey_layout(owner["levels"], owner["height_m"],
                               authored=owner.get("storey_heights_m"))[0][1]
        yield _render(row, local(shape(apron["geometry"])), local(shape(shell["geometry"])),
                      height, materials)

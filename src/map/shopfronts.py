"""Closed street elevations in campus metres; no tenant or doorway inference."""
from dataclasses import dataclass
import json
from math import isfinite

from shapely import union_all
from shapely.geometry import Point, box, shape
from twinview_compile.mesh import Part, box as cuboid, flat, rings, walls

from .storey_levels import storey_layout


@dataclass(frozen=True)
class Shopfront:
    name: str
    plan: object
    surfaces: dict
    volumes: tuple
    uv_m: dict
    glazing: str
    lamp: str
    lining: str


def _front(part, x, s, n, low, high):
    """Street-facing plane with metre UVs."""
    part.quad((x,n,low), (x,s,low), (x,s,high), (x,n,high),
              (0,low), (n-s,low), (n-s,high), (0,high))


def _window(part, panel, s, n, front, sill, lintel):
    """A shallow closed display behind real glass, never an accessible interior."""
    depth = panel["depth_m"]
    a, b = panel["piers_m"]
    for lo, hi in ((s, s+a), (n-b, n)):
        # The jamb occupies the same plane as the existing glazing return, so
        # the variation does not widen the collision shell toward the footway.
        cuboid(part("return"),front,lo,sill,front+.15,hi,lintel)
        cuboid(part("base"),front-.035,lo,sill,front+.17,hi,sill+.18)
    s, n = s+a, n-b
    back = front + depth
    mid = (s+n)/2
    inner = box(front, s, back, n)
    flat(part("return"), inner, sill)
    flat(part("return"), inner, lintel, up=False)
    _front(part("lining"), back, s, n, sill, lintel)
    # Side cheeks face into the display. Stop sight lines at the back, also
    # from sharp oblique angles where a single flat backdrop would leak.
    for y, x0, x1 in ((s, back, front), (n, front, back)):
        part("return").quad((x0,y,sill), (x1,y,sill), (x1,y,lintel), (x0,y,lintel),
                            (0,sill), (depth,sill), (depth,lintel), (0,lintel))
    cuboid(part("edge"), back-.06, s, sill, back, n, sill+.13)
    cuboid(part("lamp"), front+depth*.55, s+.26, lintel-.20,
           front+depth*.72, n-.26, lintel-.04, bottom=True)
    # Recessed double leaves and fixed showcases are graphic modules, not
    # mapped entries or evidence for how many businesses share the street.
    doors = panel["kind"] == "doors"
    bottom = sill + (.075 if doors else panel["sill_m"])
    _front(part("screen"), front+.055, s, n, bottom, lintel)
    cuboid(part("frame"), front, s, sill, front+.12, n, bottom)
    cuboid(part("frame"), front, s, lintel-.055, front+.12, n, lintel, bottom=True)
    for low, high in ((s,s+.065), (n-.065,n)):
        cuboid(part("frame"), front, low, bottom, front+.12, high, lintel-.055)
    if doors:
        # Central pair, narrow fixed sidelights, two brushed handles.
        for y in (mid-.91, mid, mid+.91):
            cuboid(part("frame"), front, y-.034, bottom, front+.11, y+.034, lintel-.055)
        cuboid(part("edge"), front-.01, s+.065, sill+2.05, front+.09, n-.065, sill+2.11, bottom=True)
        for y in (mid-.135, mid+.135):
            cuboid(part("edge"), front-.07, y-.025, sill+.74, front+.06, y+.025, sill+1.43, bottom=True)
    else:
        cuboid(part("edge"), front-.04, s+.03, bottom-.055, front+.125, n-.03, bottom+.01, bottom=True)
        cuboid(part("frame"), front, mid-.027, bottom, front+.11, mid+.027, lintel-.055)


def _render(row, apron, backdrop, height, materials):
    runs = row["west_runs_m"]
    palette = row["materials"]
    roles = {"base", "return", "edge", "screen", "roof", "board", "frame", "lamp", "lining"}
    if (not runs or set(palette) != roles or len(set(palette.values())) != len(roles)
            or not set(palette.values()) <= set(materials)):
        raise ValueError("invalid shopfront runs or finishes")
    if (len(row["panels"]) != len(runs)
            or materials[palette["screen"]]["pattern"]["kind"] != "glass"
            or not materials[palette["lamp"]]["emission"]):
        raise ValueError("invalid shopfront panel or optics")
    profile = row["section_m"]
    sill, inset, head, edge = (profile[k] for k in ("base", "reveal", "head", "edge"))
    if not (all(isfinite(n) for n in (sill, inset, head, edge, height))
            and .6 <= inset < 1 and 0 < edge < sill <= .18
            and sill+2.2 < height-head < height-edge-.14):
        raise ValueError("invalid shopfront section")

    # Runs are metre-grid returns along an oblique kerb, *not* lease boundaries.
    # The pavement's last column stays free even at every turn in the wall.
    previous = None
    for (south, north, west, east),panel in zip(runs,row["panels"],strict=True):
        if not isinstance(panel,dict) or panel.get("kind") not in {"display","doors"}:
            raise ValueError("invalid shopfront panel type")
        doors = panel["kind"] == "doors"
        a,b = panel["piers_m"]
        depth = panel["depth_m"]
        window_sill = .075 if doors else panel["sill_m"]
        if (not all(isfinite(x) for x in (a,b,depth,window_sill))
                or not .05 <= a <= .75 or not .05 <= b <= .75 or not .6 <= depth <= 2
                or not .07 <= window_sill <= .8
                or north-south-a-b < (2.02 if doors else 1.4)):
            raise ValueError("invalid shopfront panel section")
        if (not all(type(n) is int for n in (south, north, west, east))
                or north-south < 3 or west+inset+depth >= east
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
    walls(part("edge"), plan, height-edge, height, occlude_foot=False)
    for i, (s, n, w, _) in enumerate(runs):
        front = w+inset
        # Carve one tread out of the original volume. No object or collision
        # reaches into the paving on the west side of the authored footprint.
        lip = box(w, s, front, n)
        flat(part("base"), lip, sill)
        flat(part("return"), lip, lintel, up=False)
        flat(part("roof"), body[i], height)
        # Recessed, unlettered enamel board in a narrow metal channel.
        _front(part("board"), w+.025, s, n, lintel, height-edge)
        for low, high in ((lintel, lintel+.04), (height-edge-.04, height-edge)):
            cuboid(part("edge"), w, s, low, w+.07, n, high, bottom=True)
        for a, b in ((s, s+.045), (n-.045, n)):
            cuboid(part("edge"), w, a, lintel+.04, w+.07, b, height-edge-.04)
        _window(part, row["panels"][i], s, n, front, sill, lintel)
    # Only the exposed opaque returns and the back remain; never draw inside seams.
    for face, low, high in ((inner,sill,lintel), (plan,lintel,height-edge)):
        for _, ring in rings(face):
            for (x,y),(u,v) in zip(ring, ring[1:]):
                if v < y:  # already closed by the glazing and board
                    continue
                length = abs(x-u) + abs(y-v)
                part("return").quad((x,y,low), (u,v,low), (u,v,high), (x,y,high),
                                    (0,low), (length,low), (length,high), (0,high))
    return Shopfront(row["id"], plan, {m:p.positions for m,p in parts.items()}, tuple(volumes),
                     {m:p.uvs for m,p in parts.items()}, palette["screen"], palette["lamp"], palette["lining"])


def shopfronts(root, layers, local, materials):
    src = root / "twin/landscape/shopfronts.json"
    if not src.is_file():
        return
    spec = json.loads(src.read_bytes())
    if spec["format"] != "map-shopfronts/2":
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

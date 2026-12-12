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
        for y in (mid-.6, mid, mid+.6):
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
    sill, head, edge = (profile[k] for k in ("base", "head", "edge"))
    if not (all(isfinite(n) for n in (sill, head, edge, height))
            and 0 < edge < sill <= .18 and .22 <= head <= .45
            and sill+2.2 < height-head):
        raise ValueError("invalid shopfront section")

    # Runs are metre-grid returns along an oblique kerb, *not* lease boundaries.
    # The pavement's last column stays free even at every turn in the wall.
    previous = None
    for (south, north, west, east),panel in zip(runs,row["panels"],strict=True):
        if (not isinstance(panel,dict) or panel.get("kind") not in {"display","doors"}
                or type(panel.get("box_sign")) is not bool):
            raise ValueError("invalid shopfront panel type")
        doors = panel["kind"] == "doors"
        a,b = panel["piers_m"]
        depth = panel["depth_m"]
        inset = panel["recess_m"]
        window_sill = .075 if doors else panel["sill_m"]
        if (not all(isfinite(x) for x in (a,b,depth,inset,window_sill))
                or not .05 <= a <= 1.1 or not .05 <= b <= 1.1 or not .6 <= depth <= 2
                or not 1.7 <= inset <= 2.5 or not .07 <= window_sill <= .8
                or north-south-a-b < (1.4 if doors else 1.65)):
            raise ValueError("invalid shopfront panel section")
        if (not all(type(n) is int for n in (south, north, west, east))
                or north-south < 3 or west+inset+depth >= east
                or (previous is not None and south != previous)):
            raise ValueError("invalid shopfront stations")
        for n in range(south, north):
            if not apron.covers(Point(west-.5, n+.5)) or apron.covers(Point(west+.5, n+.5)):
                raise ValueError("shopfront does not follow its mapped paving edge")
        previous = north

    body = [box(w, s, e, n) for s, n, w, e in runs]
    recess = [box(w+p["recess_m"], s, e, n)
              for (s,n,w,e),p in zip(runs,row["panels"],strict=True)]
    plan, inner = union_all(body), union_all(recess)
    if (any(p.geom_type != "Polygon" or p.interiors for p in (plan, inner))
            or not plan.disjoint(backdrop)):
        raise ValueError("shopfront must be continuous and outside the dormitory")
    parts = {key: Part(key) for key in palette.values()}
    def part(role):
        return parts[palette[role]]

    volumes = []
    soffit = height-head
    for group, low, high in ((body, 0, sill), (recess, sill, soffit), (body, soffit, height)):
        volumes.extend((p, low, high) for p in group)

    # The roof shares the full plan, not one suspended fascia per tenancy.
    # Partition only its horizontal triangles for the game spatial batcher.
    walls(part("base"), plan, 0, sill)
    walls(part("return"), plan, soffit, height-edge, occlude_foot=False)
    walls(part("edge"), plan, height-edge, height, occlude_foot=False)
    for i, ((s, n, w, _), panel) in enumerate(zip(runs,row["panels"],strict=True)):
        front = w+panel["recess_m"]
        walk = box(w, s, front, n)
        flat(part("base"), walk, sill)
        flat(part("return"), walk, soffit, up=False)
        flat(part("roof"), body[i], height)
        _window(part, panel, s, n, front, sill, soffit)

        # Blank projecting sign boxes have exposed ends and a narrow trim,
        # and are behind the eave instead of replacing the eave face.
        if panel["box_sign"]:
            a, b = panel["piers_m"]
            lo, hi = s+a+.13, n-b-.13
            sign_x, sign_bottom = front-.73, soffit-.34
            sign_back = front-.43
            cuboid(part("board"), sign_x, lo, sign_bottom, sign_back, hi,
                   soffit-.06, bottom=True)
            cuboid(part("edge"), sign_x-.013, lo, sign_bottom-.047,
                   sign_back+.012, hi, sign_bottom, bottom=True)
            for y0,y1 in ((lo+.12,lo+.19),(hi-.19,hi-.12)):
                cuboid(part("edge"),sign_x+.09,y0,soffit-.07,sign_x+.16,y1,soffit)
            volumes.append((box(sign_x-.013,lo,sign_back+.012,hi),sign_bottom-.047,soffit))

    # Close only opaque returns and backs, including the stepped
    # corner where a narrow door face meets the side glazing.
    for _, ring in rings(inner):
        for (x,y),(u,v) in zip(ring, ring[1:]):
            if v < y:  # closed by a window assembly
                continue
            length = abs(x-u) + abs(y-v)
            part("return").quad((x,y,sill), (u,v,sill), (u,v,soffit), (x,y,soffit),
                                (0,sill), (length,sill), (length,soffit), (0,soffit))

    # A sparse outer column line sets the depth of a public covered walk.
    # Columns are clear of the apron and over 1.35 m from the glazing line.
    columns = []
    indexes = row["outer_columns"]
    if sorted(set(indexes)) != indexes or not indexes or indexes[-1] >= len(runs) or indexes[0] < 0:
        raise ValueError("invalid shopfront column stations")
    for i in indexes:
        s, _, w, _ = runs[i]
        x0,x1,z0,z1 = w+.07,w+.41,s+.28,s+.65
        columns.append(box(x0,z0,x1,z1))
        cuboid(part("return"),x0,z0,sill+.21,x1,z1,soffit)
        cuboid(part("base"),x0,z0,sill,x1,z1,sill+.21)
        volumes.append((columns[-1],sill,soffit))

    # A single metre-scale walkway must exist underneath the connected roof.
    # Erode by the 0.30 m avatar half-width; no loose shortcuts around the columns.
    clear_walk = plan.difference(union_all([inner,*columns])).buffer(-.3, join_style="mitre")
    if (clear_walk.geom_type != "Polygon" or clear_walk.is_empty
            or clear_walk.bounds[1] > plan.bounds[1]+.6
            or clear_walk.bounds[3] < plan.bounds[3]-.6):
        raise ValueError("shopfront covered walk lacks continuous clearance")
    return Shopfront(row["id"], plan, {m:p.positions for m,p in parts.items()}, tuple(volumes),
                     {m:p.uvs for m,p in parts.items()}, palette["screen"], palette["lamp"], palette["lining"])


def shopfronts(root, layers, local, materials):
    src = root / "twin/landscape/shopfronts.json"
    if not src.is_file():
        return
    spec = json.loads(src.read_bytes())
    if spec["format"] != "map-shopfronts/3":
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

"""Low gatehouses: one basin-relative author plan for rendering and collision."""
from dataclasses import dataclass, field
import json

from shapely import union_all
from shapely.affinity import affine_transform
from shapely.geometry import box, shape
from twinview_compile.mesh import Part, flat, walls

from .gateway_scene import plan_frame


@dataclass(frozen=True)
class Gatehouse:
    name: str
    plan: object
    surfaces: dict
    volumes: tuple
    uv_m: dict = field(default_factory=dict)


def _render(spec, frame):
    parts = {k: Part(spec[k]) for k in ("wall", "trim", "roof", "glazing")}
    volumes = []
    footprint = []

    def transform(x, n, y):
        a,b,d,e,u,v = frame
        return a*x+b*n+u, d*x+e*n+v, y

    def mass(part, bounds, bottom, top, *, cap=True):
        plan = affine_transform(box(*bounds), frame)
        walls(parts[part], plan, bottom, top, occlude_foot=False)
        if cap:
            flat(parts[part], plan, top)
        volumes.append((plan,bottom,top))
        return plan

    for room in spec["rooms"]:
        u0,v0,u1,v1 = room["bounds_m"]
        deck,rim = room["deck_m"],room["rim_m"]
        if not (1.2 < u1-u0 < 15 and 1.2 < v1-v0 < 15 and 2 < deck < 5 and .1 <= rim <= .4):
            raise ValueError("gatehouse room must be a bounded one-storey volume")
        plan = mass("wall", room["bounds_m"], 0., deck, cap=False)
        footprint.append(plan)
        flat(parts["roof"], plan, deck)
        w = .14
        for trim in ((u0,v0,u1,v0+w),(u0,v1-w,u1,v1),
                     (u0,v0+w,u0+w,v1-w),(u1-w,v0+w,u1,v1-w)):
            mass("trim",trim,deck,deck+rim)
        for off in room.get("roof_dividers_from_west_m", ()):
            if not w*2 < off < u1-u0-w*2:
                raise ValueError("roof divider outside gatehouse")
            mass("trim",(u0+off-w/2,v0+w,u0+off+w/2,v1-w),deck,deck+rim)

        # Glass is a material inset on a closed staff volume, not a false doorway.
        # Thin sill/mullions sit proud of the glass so the observed bay reads at distance.
        inset, gap, low, high = .32,.015,.72,min(deck-.32,2.3)
        for face in room.get("window_faces", ()):
            if face == "east":
                start,end = v0+inset,v1-inset
                point = lambda t,y,d: transform(u1+d,t,y)
            elif face == "south":
                start,end = u0+inset,u1-inset
                point = lambda t,y,d: transform(t,v0-d,y)
            else:
                raise ValueError("unwitnessed gatehouse window face")

            def panel(part, a, b, lo, hi, depth):
                parts[part].quad(point(a,lo,depth), point(b,lo,depth),
                                 point(b,hi,depth), point(a,hi,depth),
                                 (a,lo), (b,lo), (b,hi), (a,hi))

            panel("glazing",start,end,low,high,gap)
            for y in (low,high):
                panel("trim",start,end,y-.032,y+.032,2*gap)
            panes = max(2,round((end-start)/1.05))
            for i in range(panes+1):
                t = start+(end-start)*i/panes
                panel("trim",t-.027,t+.027,low,high,2*gap)
    plan = union_all(footprint)
    if plan.geom_type != "Polygon" or plan.area > 120:
        raise ValueError("gatehouse wings must form one compact unit")
    surfaces = {p.material:p.positions for p in parts.values() if p.positions}
    uv_m = {p.material:p.uvs for p in parts.values() if p.positions}
    return Gatehouse(spec["id"],plan,surfaces,tuple(volumes),uv_m)


def gatehouses(root, layers, local):
    source = root/"twin/landscape/gatehouses.json"
    if not source.is_file():
        return
    waters = {f["properties"]["id"]:local(shape(f["geometry"])) for f in layers["waters"]}
    for spec in json.loads(source.read_bytes()):
        basin = waters[spec["anchor_basin"]]
        _, frame = plan_frame(basin)
        unit = _render(spec,frame)
        near = unit.plan.buffer(3.5)
        if near.intersects(basin) or any(
                near.intersects(local(shape(f["geometry"])))
                for f in layers["ways"] if f["geometry"]
                and f["properties"].get("kind") in {"service","path","footway","pedestrian","curated_path"}):
            raise ValueError("gatehouse does not leave room beside a mapped public approach")
        yield unit

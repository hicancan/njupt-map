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
    palette = {material: Part(material) for material in (
        *(spec[k] for k in ("wall", "trim", "roof", "glazing")),
        *(spec[k] for k in ("panel", "mullion") if k in spec),
    )}
    parts = {k: palette[spec[k]] for k in ("wall", "trim", "roof", "glazing", "panel", "mullion") if k in spec}
    volumes = []
    footprint = []

    def transform(x, n, y):
        a,b,d,e,u,v = frame
        return a*x+b*n+u, d*x+e*n+v, y

    def projected(plan):
        return affine_transform(plan, frame)

    def mass(part, bounds, bottom, top, *, cap=True):
        plan = projected(box(*bounds))
        walls(parts[part], plan, bottom, top, occlude_foot=False)
        if cap:
            flat(parts[part], plan, top)
        volumes.append((plan,bottom,top))
        return plan

    # A shallow unoccupied relief with a solid back. Generate the collision
    # pieces from the same author cuts, not a hidden block over the glass.
    def recessed_walls(bounds, deck, cuts):
        shell = box(*bounds)
        heights = sorted({0.,deck,*(y for _,lo,hi in cuts for y in (lo,hi))})
        xs = sorted({bounds[0],bounds[2],*(x for g,_,_ in cuts for x in g.bounds[::2])})
        ns = sorted({bounds[1],bounds[3],*(n for g,_,_ in cuts for n in g.bounds[1::2])})
        wall = parts["wall"]
        previous = None
        occupancies = {}
        for lo,hi in zip(heights,heights[1:]):
            openings = union_all([g for g,y0,y1 in cuts if y0 <= lo < y1])
            plan = shell.difference(openings)
            if plan.geom_type != "Polygon" or plan.is_empty:
                raise ValueError("gatehouse recess cannot divide the staff volume")
            walls(wall,projected(plan),lo,hi,occlude_foot=False)
            if previous is not None:
                # Actual sills and lintel undersides, not coplanar caps inside mass.
                for geom,up in ((previous.difference(plan),True),(plan.difference(previous),False)):
                    for face in getattr(geom,"geoms",(geom,)):
                        if face.geom_type == "Polygon" and not face.is_empty:
                            flat(wall,projected(face),lo,up=up)
            # Fuse covered rectangles instead of subdividing the entire
            # base at each reveal edge. Also fuse the same box up the y-axis.
            open_rectangles = {}
            rectangles = []
            for x0,x1 in zip(xs,xs[1:]):
                runs = []
                for n0,n1 in zip(ns,ns[1:]):
                    if plan.covers(box(x0,n0,x1,n1)):
                        if runs and runs[-1][1] == n0:
                            runs[-1] = runs[-1][0],n1
                        else:
                            runs.append((n0,n1))
                continued = {}
                for n0,n1 in runs:
                    left = open_rectangles.pop((n0,n1),(x0,n0,x1,n1))[0]
                    continued[n0,n1] = left,n0,x1,n1
                rectangles.extend(open_rectangles.values())
                open_rectangles = continued
            for bounds in (*rectangles,*open_rectangles.values()):
                spans = occupancies.setdefault(bounds,[])
                if spans and spans[-1][1] == lo:
                    spans[-1] = spans[-1][0],hi
                else:
                    spans.append((lo,hi))
            previous = plan
        for bounds,spans in occupancies.items():
            patch = projected(box(*bounds))
            volumes.extend((patch,lo,hi) for lo,hi in spans)
        return projected(shell)

    for room in spec["rooms"]:
        u0,v0,u1,v1 = room["bounds_m"]
        deck,rim = room["deck_m"],room["rim_m"]
        if not (1.2 < u1-u0 < 15 and 1.2 < v1-v0 < 15 and 2 < deck < 5 and .1 <= rim <= .4):
            raise ValueError("gatehouse room must be a bounded one-storey volume")

        def dimension(face):
            if face == "east":
                return v0,v1,lambda t,y,d: transform(u1+d,t,y)
            if face == "south":
                return u0,u1,lambda t,y,d: transform(t,v0-d,y)
            raise ValueError("unwitnessed gatehouse window face")

        def slot(face, start, end, depth, low, high):
            begin,finish,_ = dimension(face)
            if not (begin+.12 <= start < end <= finish-.12
                    and .12 <= depth <= .6 and 0 <= low < high <= deck-.2):
                raise ValueError("gatehouse relief escapes its frame")
            cut = box(u1-depth,start,u1,end) if face == "east" else box(start,v0,end,v0+depth)
            cuts.append((cut,low,high))

        cuts = []
        for recess in room.get("recesses", ()):
            slot(recess["face"],*recess["span_m"],recess["depth_m"],*recess["height_m"])
        glazing = room.get("glazed_panel")
        windows = room.get("window_faces", ())
        if glazing:
            inset,reveal = glazing["jamb_m"],glazing["depth_m"]
            sill,head = glazing["glass_m"]
            toe = glazing["toe_m"]
            if not (reveal+.02 <= inset <= .45 and .04 <= toe < sill-.3 < head-.75 and head <= deck-.22
                    and windows and "panel" in parts and "mullion" in parts
                    and type(glazing["columns"]) is int and 2 <= glazing["columns"] <= 8):
                raise ValueError("invalid closed gatehouse glazed panel")
            for face in windows:
                start,end,_ = dimension(face)
                slot(face,start+inset,end-inset,reveal,toe,deck-.2)

        plan = recessed_walls(room["bounds_m"],deck,cuts) if cuts else mass("wall",room["bounds_m"],0.,deck,cap=False)
        footprint.append(plan)
        flat(parts["roof"], plan, deck)
        w = room.get("rim_width_m",.14)
        if not .12 <= w <= .4:
            raise ValueError("gatehouse roof edge must remain a narrow rim")
        for trim in ((u0,v0,u1,v0+w),(u0,v1-w,u1,v1),
                     (u0,v0+w,u0+w,v1-w),(u1-w,v0+w,u1,v1-w)):
            mass("trim",trim,deck,deck+rim)
        for off in room.get("roof_dividers_from_west_m", ()):
            if not w*2 < off < u1-u0-w*2:
                raise ValueError("roof divider outside gatehouse")
            mass("trim",(u0+off-w/2,v0+w,u0+off+w/2,v1-w),deck,deck+rim)

        for face in windows:
            start,end,point = dimension(face)

            def panel(part, a, b, lo, hi, depth):
                parts[part].quad(point(a,lo,depth), point(b,lo,depth),
                                 point(b,hi,depth), point(a,hi,depth),
                                 (a,lo), (b,lo), (b,hi), (a,hi))

            if glazing:
                start,end = start+inset,end-inset
                back = -reveal + .012
                panel("panel",start,end,toe,sill,back)
                panel("panel",start,end,head,deck-.2,back)
                panel("glazing",start,end,sill,head,back)
                grid = back+.014
                for y in (sill,sill+(head-sill)*.43,head):
                    panel("mullion",start,end,y-.023,y+.023,grid)
                for i in range(glazing["columns"]+1):
                    t = start+(end-start)*i/glazing["columns"]
                    panel("mullion",max(start,t-.026),min(end,t+.026),sill,head,grid+.002)
            else:
                # Previous unprofiled gatehouses keep their simple closed lites.
                start,end = start+.32,end-.32
                low,high,gap = .72,min(deck-.32,2.3),.015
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
    surfaces = {m:p.positions for m,p in palette.items() if p.positions}
    uv_m = {m:p.uvs for m,p in palette.items() if p.positions}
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

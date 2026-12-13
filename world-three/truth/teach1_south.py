"""Registered Qiu Shi teaching wing with a light-framed south facade."""
import json
from math import hypot

from shapely import get_parts, orient_polygons

from compile import CODE_ROOT, ROOT
from facade_mesh import lid, patch, wall


TEACH1 = "仙林/教1"


def pane_row(mesh, at, left, right, bottom, top, opening, config, level, band, *, panes=2):
    sill = bottom + opening["sill_m"]
    head = sill + opening["h_m"]
    if not bottom < sill < head < top:
        raise ValueError("authored window height does not fit registered storey")
    lip = band["h_m"] if level != 1 else 0
    lead = min(lip, top-head)
    if lead:
        wall(mesh, "tile-white", at(left), at(right), top-lead, top)
    wall(mesh, "tile-warm-grey", at(left), at(right), head, top-lead)
    wall(mesh, "tile-warm-grey", at(left), at(right), bottom, sill)
    depth = config["window_reveal_m"]
    bore = config["frame_width_m"]
    for z, reverse in ((sill, False), (head, True)):
        patch(mesh, "tile-white", [(*at(left), z), (*at(right), z),
                                   (*at(right, depth), z), (*at(left, depth), z)],
              [(left, 0), (right, 0), (right, depth), (left, depth)], reverse)
    wall(mesh, "tile-white", at(left), at(left, depth), sill, head)
    wall(mesh, "tile-white", at(right, depth), at(right), sill, head)

    # Frame the panes inside each recess; light mullions punctuate a dark belt.
    zsplit = sill + (head-sill)*config["transom_height_fraction"]
    splits = [(left, left+bore, True)]
    edge = left+bore
    for index in range(1, panes):
        mullion = left+(right-left)*index/panes
        splits += [(edge, mullion-bore/2, False),
                   (mullion-bore/2, mullion+bore/2, True)]
        edge = mullion+bore/2
    splits += [(edge, right-bore, False), (right-bore, right, True)]
    for l, r, frame in splits:
        if frame:
            wall(mesh, "tile-white", at(l, depth), at(r, depth), sill, head)
        else:
            for y, z, mat in [(sill, sill+bore, "tile-white"),
                              (sill+bore, zsplit-bore/2, "glass-blue"),
                              (zsplit-bore/2, zsplit+bore/2, "tile-white"),
                              (zsplit+bore/2, head-bore, "glass-dark"),
                              (head-bore, head, "tile-white")]:
                wall(mesh, mat, at(l, depth), at(r, depth), y, z)


def vent_band(mesh, at, lo, hi, bottom, top, vent):
    """Back opaque pockets with tile reveals; the exterior collision stays solid."""
    w, h = vent["w_m"], vent["h_m"]
    cols, rows = vent["cols"], vent["rows"]
    depth = vent["reveal_m"]
    left = (lo+hi-w)/2
    sill = bottom+vent["sill_m"]
    if not lo < left < left+w < hi or not bottom < sill < sill+h < top or depth <= 0:
        raise ValueError("vent grid does not fit the mapped end wall")
    opaque = "tile-white"
    z0 = bottom
    for j in range(rows):
        centre = sill+(j+.5)*h/rows
        low, high = centre-.30*h/rows, centre+.30*h/rows
        wall(mesh, opaque, at(lo), at(hi), z0, low)
        x0 = lo
        for i in range(cols):
            centre = left+(i+.5)*w/cols
            l, r = centre-.25*w/cols, centre+.25*w/cols
            wall(mesh, opaque, at(x0), at(l), low, high)
            wall(mesh, vent["recess"], at(l, depth), at(r, depth), low, high)
            wall(mesh, opaque, at(l), at(l, depth), low, high)
            wall(mesh, opaque, at(r, depth), at(r), low, high)
            for z, reverse in ((low, False), (high, True)):
                patch(mesh, opaque, [(*at(l), z), (*at(r), z), (*at(r, depth), z),
                                     (*at(l, depth), z)],
                      [(l, 0), (r, 0), (r, depth), (l, depth)], reverse)
            x0 = r
        wall(mesh, opaque, at(x0), at(hi), low, high)
        z0 = high
    wall(mesh, opaque, at(lo), at(hi), z0, top)


def south_wall(mesh, a, b, seat, floors, facade, band, config, *, paired=False, vent=None):
    dx, dy = b[0]-a[0], b[1]-a[1]
    width = hypot(dx, dy)

    def at(t, depth=0):
        return a[0] + (t*dx-depth*dy)/width, a[1] + (t*dy+depth*dx)/width

    lo, hi = config["west_end_wall_m"], width-config["east_end_wall_m"]
    bays = max(1, round((hi-lo)/facade["bay_m"]))
    pitch = (hi-lo)/bays
    openings = []
    style = config.get("south_openings") if paired else None
    for i, (floor0, floor1) in enumerate(zip(floors, floors[1:]), 1):
        pattern = str(i) if i == 1 else ("2-4" if i < 5 else "5-")
        opening, = facade["floors"][pattern]["A"]
        span = min(opening["w_m"], pitch-facade["piers"]["w_m"])
        bottom, top = seat+floor0, seat+floor1
        start = 0.
        for j in range(bays):
            x = lo + pitch*(.5 + j)
            l, r = x-span/2, x+span/2
            row, pane_style, panes = opening, config, 2
            if style and i in style["rows"]:
                def half_pier(k):
                    key = "primary" if k % style["every_primary_pier"] == 0 else "secondary"
                    return style[f"{key}_pier_half_m"]

                l, r = lo+pitch*j+half_pier(j), lo+pitch*(j+1)-half_pier(j+1)
                pane_style = {**config, "window_reveal_m": style["main_reveal_m"]}
                panes = style["subdivisions"]
            elif style and i == len(floors)-1:
                pad = style["gallery_pier_half_m"]
                l, r = lo+pitch*j+pad, lo+pitch*(j+1)-pad
                row = {**opening, "sill_m": style["gallery_sill_m"],
                       "h_m": style["gallery_height_m"]}
                pane_style = {**config, "window_reveal_m": style["gallery_reveal_m"]}
                panes = style["subdivisions"]
            if not l < r:
                raise ValueError("authored pilasters close the teaching window")
            x = (l+r)/2
            wall(mesh, "tile-white", at(start), at(l), bottom, top)
            pane_row(mesh, at, l, r, bottom, top, row, pane_style, i, band, panes=panes)
            openings.append(dict(storey=i, sill_m=round(bottom+row["sill_m"],6),
                                 head_m=round(bottom+row["sill_m"]+row["h_m"],6),
                                 centre_en=[round(q,6) for q in at(x)],
                                 **(dict(span_m=[round(l,6),round(r,6)], panes=panes)
                                    if style else {})))
            start = r
        if vent:
            wall(mesh, "tile-white", at(start), at(hi), bottom, top)
            vent_band(mesh, at, hi, width, bottom, top, vent)
        else:
            wall(mesh, "tile-white", at(start), b, bottom, top)
    return openings


def build_teach1(scene, *, include_west=False):
    conf = json.loads((CODE_ROOT / "world-three/authors/teach1_south.json").read_bytes())
    if conf["owner"] != TEACH1:
        raise ValueError("wrong building in south facade recipe")
    recipe = json.loads((ROOT/"twin/buildings/教1.json").read_bytes())
    building = scene.lookup("buildings", TEACH1)
    h = building["properties"]["storey_heights_m"]
    if len(h) != building["properties"]["levels"]:
        raise ValueError("教1 has no consistent registered storey schedule")
    floors = [0.]
    for height in h:
        floors.append(round(floors[-1]+height, 6))
    shell, roof = [scene.lookup("building_forms", f"form/{TEACH1}/{x}") for x in ("174", "175")]
    low, high = [f["properties"] for f in (shell, roof)]
    if low["base"] != 0 or low["top"] != high["base"] or abs(floors[-1]-low["top"]) > .001:
        raise ValueError("教1 storeys do not meet the mapped eave")
    seat = scene.seat(TEACH1)
    roof_plan = orient_polygons(scene.polygon(roof))
    # Building-layer wall outline beneath the wider registered form; no overhang
    # is fabricated outside the mapped eave and the courtyard remains open.
    body = orient_polygons(scene.polygon(building).intersection(scene.polygon(shell)))
    facade = recipe["facades"][0]
    band, = [row for row in recipe["bands"] if row["c"] == "floor-band"]
    full = list(body.exterior.coords)
    south = [(a,b) for a,b in zip(full,full[1:]) if b[0]-a[0]>facade["where"]["min_length_m"] and
             min(a[1],b[1]) < body.bounds[1]+2]
    if not south:
        raise ValueError("教1 mapped south wall could not be selected")
    vent_config = conf["south_end_vent"]
    v = vent_config["east_corner_en"]
    vent_hosts = [(a,b) for a,b in south if hypot(b[0]-v[0], b[1]-v[1])
                  < vent_config["corner_tolerance_m"]]
    if len(vent_hosts) != 1:
        raise ValueError("教1 south end-wall evidence no longer identifies a unique host")
    vent_span, = vent_hosts
    east_rule, = [row for row in recipe["facades"] if row["where"].get("facing") == ["E"]]
    vent_rule, = east_rule["floors"]["all"]["A"]
    if vent_rule["c"] != "vent-grid":
        raise ValueError("教1 no longer uses the shared vent grid")
    components = json.loads((ROOT/"twin/vocabulary/components.json").read_bytes())
    shared = components["vent-grid"]
    vent = {**shared["defaults"], **vent_rule, **shared["materials"],
            "reveal_m": vent_config["reveal_m"]}
    openings, skin, cap = [], {}, {}
    west_metadata = None
    west = set()
    if include_west:
        from teach1_west import recipe as west_recipe, west_spans
        cfg = west_recipe()
        west = west_spans(body, facade["where"]["min_length_m"])
        if not west or west & set(south):
            raise ValueError("west teaching wing not distinct from the south facade")
        west_conf = {**conf, "west_end_wall_m": cfg["near_end_wall_m"], "east_end_wall_m": cfg["far_end_wall_m"]}
        west_metadata = dict(west_openings=[], west_portal_status=cfg["portal_status"])
    for ix, ring in enumerate((body.exterior, *body.interiors)):
        for a,b in zip(ring.coords,list(ring.coords)[1:]):
            if not ix and (a,b) in south:
                openings.extend(south_wall(skin, a, b, seat, floors, facade, band, conf, paired=True,
                                           vent=vent if (a,b) == vent_span else None))
            elif not ix and (a,b) in west:
                west_metadata["west_openings"].extend(
                    south_wall(skin, a, b, seat, floors, facade, band, west_conf))
            else:
                wall(skin, recipe["wall"], a, b, seat, seat+low["top"])
    for ring in (roof_plan.exterior, *roof_plan.interiors):
        for a,b in zip(ring.coords,list(ring.coords)[1:]):
            wall(cap, "tile-white", a, b, seat+high["base"], seat+high["top"])
    lid(cap, recipe["roof"]["material"], roof_plan, seat+high["top"])
    for covered in get_parts(roof_plan.difference(body)):
        lid(cap, "tile-warm-grey", covered, seat+high["base"], True)

    groups = {row["properties"]["id"]: [
        dict(material=k, positions=ps, uv=uv) for k,(ps,uv) in sorted(mesh.items())
    ] for row,mesh in ((shell,skin),(roof,cap))}
    uses = {m["material"] for group in groups.values() for m in group}
    return dict(schema="world-three-teach1-south/v1", owner=TEACH1, groups=groups,
                seat_m=seat, storeys_m=floors, openings=openings, evidence_commit=conf["evidence_commit"],
                materials={k:scene.materials[k] for k in sorted(uses)}, **(west_metadata or {}))

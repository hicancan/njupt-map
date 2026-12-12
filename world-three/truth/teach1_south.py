"""Registered Qiu Shi teaching wing with a light-framed south facade."""
import json
from math import hypot

from shapely import get_parts, orient_polygons

from compile import ROOT
from facade_mesh import lid, patch, wall


TEACH1 = "仙林/教1"


def pane_row(mesh, at, left, right, bottom, top, opening, config, level, band):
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
    mid = (left + right) / 2
    zsplit = sill + (head-sill)*config["transom_height_fraction"]
    splits = ((left, left+bore, "tile-white"), (left+bore, mid-bore/2, None),
              (mid-bore/2, mid+bore/2, "tile-white"), (mid+bore/2, right-bore, None),
              (right-bore, right, "tile-white"))
    for l, r, frame in splits:
        if frame:
            wall(mesh, frame, at(l, depth), at(r, depth), sill, head)
        else:
            for y, z, mat in [(sill, sill+bore, "tile-white"),
                              (sill+bore, zsplit-bore/2, "glass-blue"),
                              (zsplit-bore/2, zsplit+bore/2, "tile-white"),
                              (zsplit+bore/2, head-bore, "glass-dark"),
                              (head-bore, head, "tile-white")]:
                wall(mesh, mat, at(l, depth), at(r, depth), y, z)


def south_wall(mesh, a, b, seat, floors, facade, band, config):
    dx, dy = b[0]-a[0], b[1]-a[1]
    width = hypot(dx, dy)

    def at(t, depth=0):
        return a[0] + (t*dx-depth*dy)/width, a[1] + (t*dy+depth*dx)/width

    lo, hi = config["west_end_wall_m"], width-config["east_end_wall_m"]
    bays = max(1, round((hi-lo)/facade["bay_m"]))
    pitch = (hi-lo)/bays
    openings = []
    for i, (floor0, floor1) in enumerate(zip(floors, floors[1:]), 1):
        pattern = str(i) if i == 1 else ("2-4" if i < 5 else "5-")
        opening, = facade["floors"][pattern]["A"]
        span = min(opening["w_m"], pitch-facade["piers"]["w_m"])
        bottom, top = seat+floor0, seat+floor1
        start = 0.
        for j in range(bays):
            x = lo + pitch*(.5 + j)
            l, r = x-span/2, x+span/2
            wall(mesh, "tile-white", at(start), at(l), bottom, top)
            pane_row(mesh, at, l, r, bottom, top, opening, config, i, band)
            openings.append(dict(storey=i, sill_m=round(bottom+opening["sill_m"],6),
                                 head_m=round(bottom+opening["sill_m"]+opening["h_m"],6),
                                 centre_en=[round(q,6) for q in at(x)]))
            start = r
        wall(mesh, "tile-white", at(start), b, bottom, top)
    return openings


def build_teach1(scene, *, include_west=False):
    conf = json.loads((ROOT / "world-three/authors/teach1_south.json").read_bytes())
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
                openings.extend(south_wall(skin, a, b, seat, floors, facade, band, conf))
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

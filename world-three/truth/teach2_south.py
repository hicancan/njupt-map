"""Build the registered Zhi Xing massing; separate observed and inferred finishes."""
import json
from math import hypot, isclose

from shapely import get_parts, orient_polygons

from compile import CODE_ROOT, ROOT
from context import floor_band_segments
from facade_mesh import lid, patch, wall
from teach2_wings import exterior


TEACH2 = "仙林/教2"
BODY_IDS = ("176", "177", "178")
ROOF_IDS = ("179", "180", "181")


def _plain_wall(mesh, mat, a, b, bottom, top, guides):
    for material, lo, hi in floor_band_segments(mat, bottom, top, guides):
        wall(mesh, material, a, b, lo, hi)


def _ring(mesh, plan, mat, bottom, top, guides=()):
    for poly in get_parts(plan):
        for ring in (poly.exterior, *poly.interiors):
            path = list(ring.coords)
            for a, b in zip(path, path[1:]):
                _plain_wall(mesh, mat, a, b, bottom, top, guides)


def _gallery_pairs(width, margin, spec):
    fractions = spec["group_span_fractions"]
    inner = spec["inner_post_m"]
    boundary = spec["group_post_m"]
    if len(fractions) != 3 or min(fractions) <= 0 or not isclose(sum(fractions), 1):
        raise ValueError("gallery groups must partition the south wall")
    if not 0 < inner < boundary:
        raise ValueError("gallery group separators must be wider than their inner posts")
    x = margin
    openings = []
    for fraction in fractions:
        span = (width-2*margin)*fraction
        mid, end = x+span/2, x+span
        pair = [(x+boundary/2, mid-inner/2), (mid+inner/2, end-boundary/2)]
        if any(right <= left for left,right in pair):
            raise ValueError("gallery openings do not fit the mapped recess")
        openings.extend(pair)
        x = end
    return openings


def _notch(mesh, a, b, seat, floors, art, conf):
    dx, dn = b[0] - a[0], b[1] - a[1]
    width = hypot(dx, dn)

    def point(x, depth=0):
        return a[0] + (x*dx-depth*dn)/width, a[1] + (x*dn+depth*dx)/width

    margin = art["margin_m"]
    bays = round((width-2*margin) / art["bay_m"])
    pitch = (width-2*margin)/bays
    pier = art["piers"]["w_m"]
    if bays < 2 or pier >= pitch or margin < 0:
        raise ValueError("south notch bay recipe does not fit the mapped wall")
    gallery = _gallery_pairs(width, margin, conf["upper_gallery"])
    first = conf["covered_levels"][0]-1
    _plain_wall(mesh, "tile-warm-grey", a, b, seat, seat+floors[first],
                [seat+h for h in floors[1:first]])
    for level in conf["covered_levels"]:
        lo, hi = (seat+v for v in floors[level-1:level+1])
        upper = level == len(floors)-1
        opening, = art["floors"]["5-" if level >= 5 else "2-4"]["A"]
        sill = lo + (conf["top_rail_above_floor_m"] if upper else opening["sill_m"])
        head = hi - .42 if upper else sill + opening["h_m"]
        depth = conf["upper_reveal_m"] if upper else conf["window_reveal_m"]
        span = min(pitch-pier, opening["w_m"])
        if not (lo < sill < head < hi and depth > 0):
            raise ValueError("south recess does not fit the registered floors")
        cursor = 0.
        openings = gallery if upper else [
            (margin+pitch*(i+.5)-span/2, margin+pitch*(i+.5)+span/2)
            for i in range(bays)
        ]
        for left, right in openings:
            centre = (left+right)/2
            wall(mesh, "tile-white", point(cursor), point(left), lo, hi)
            wall(mesh, "tile-warm-grey", point(left), point(right), lo, sill)
            wall(mesh, "tile-white", point(left), point(right), head, hi)
            for z, reverse in ((sill, False), (head, True)):
                patch(mesh, "tile-warm-grey",
                      [(*point(left),z),(*point(right),z),(*point(right,depth),z),(*point(left,depth),z)],
                      [(left,0),(right,0),(right,depth),(left,depth)], reverse)
            wall(mesh, "tile-white", point(left), point(left,depth), sill, head)
            wall(mesh, "tile-white", point(right,depth), point(right), sill, head)
            if upper:
                rail = conf["upper_rail_setback_m"]
                if not 0 < rail < depth:
                    raise ValueError("gallery rail must sit inside the registered facade")
                wall(mesh, "alu-grey", point(left,rail), point(right,rail), sill+.30, sill+.34)
                wall(mesh, "alu-grey", point(centre-.035,rail), point(centre+.035,rail), sill, sill+.30)
            # The top belt is a shaded reveal, not a claim the gallery is passable.
            mid = (left+right)/2
            wall(mesh, "glass-dark", point(left,depth), point(mid-.04,depth), sill, head)
            wall(mesh, "alu-grey", point(mid-.04,depth), point(mid+.04,depth), sill, head)
            wall(mesh, "glass-blue", point(mid+.04,depth), point(right,depth), sill, head)
            cursor = right
        wall(mesh, "tile-white", point(cursor), b, lo, hi)
    return dict(span_m=round(width,3), bays_per_level=bays, gallery_bays=len(gallery),
                levels=conf["covered_levels"])


def build_teach2(scene, *, teaching_wings=False):
    conf = json.loads((CODE_ROOT/"world-three/authors/teach2_south.json").read_bytes())
    if conf["owner"] != TEACH2 or conf["part"] != "south-notch" or conf["entrances"] != "unplaced":
        raise ValueError("unapproved Zhi Xing author scope")
    house = scene.lookup("buildings", TEACH2)["properties"]
    recipe = json.loads((ROOT/"twin/buildings/教2.json").read_bytes())
    art = recipe["facades"][1]
    floors = [0.]
    for height in house["storey_heights_m"]:
        floors.append(round(floors[-1]+height, 6))
    forms = {key:scene.lookup("building_forms", f"form/{TEACH2}/{key}")
             for key in (*BODY_IDS,*ROOF_IDS)}
    plans = {key:orient_polygons(scene.polygon(row)) for key,row in forms.items()}
    extents = {key:(row["properties"]["base"],row["properties"]["top"]) for key,row in forms.items()}
    if len(floors) != house["levels"]+1 or any(extents[key][0] != 0 for key in BODY_IDS):
        raise ValueError("unexpected Zhi Xing mapped base or storeys")
    for body, roof in zip(BODY_IDS, ROOF_IDS):
        if extents[body][1] != extents[roof][0] or not plans[body].equals(plans[roof]):
            raise ValueError("Zhi Xing mapped roof no longer fits body")
    if tuple(extents[k][1] for k in BODY_IDS) != (floors[-2],floors[-2],floors[-1]):
        raise ValueError("Zhi Xing wings and connector do not fit the registered storeys")

    seat = scene.seat(TEACH2)
    centre = plans["178"]
    points = list(centre.exterior.coords)
    # The longest eastward edge on the southern step is the observed recessed
    # wall of the connector, distinct from the authored wings.
    a, b = max(((a,b) for a,b in zip(points,points[1:]) if b[0] > a[0]
                and min(a[1],b[1]) < centre.bounds[1]+1), key=lambda edge: edge[1][0]-edge[0][0])
    if b[0]-a[0] < 25:
        raise ValueError("mapped south notch could not be matched")
    groups, wings = {}, {}
    for body, roof in zip(BODY_IDS, ROOF_IDS):
        shell, cap = {}, {}
        body_plan = plans[body] if body == "178" else orient_polygons(plans[body].difference(centre))
        guides = [seat+h for h in floors[1:] if h < extents[body][1]]
        if body == "178":
            for start, end in zip(points,points[1:]):
                if (start,end) == (a,b):
                    receipt = _notch(shell, a,b,seat,floors,art,conf)
                else:
                    _plain_wall(shell, "tile-warm-grey", start,end,seat,seat+extents[body][1],guides)
        elif teaching_wings:
            wings[body] = exterior(shell,body_plan,centre,scene,[seat+h for h in floors[:-1]],
                                    recipe,conf["wings"],_plain_wall,east=body=="177")
        else:
            _ring(shell, body_plan, "tile-warm-grey", seat, seat+extents[body][1], guides)
        lo, hi = (seat+h for h in extents[roof])
        _ring(cap, body_plan, "tile-white", lo, hi)
        for poly in get_parts(body_plan):
            lid(cap, "roof-membrane", poly, hi)
        for key, batch in ((body,shell),(roof,cap)):
            groups[forms[key]["properties"]["id"]] = [
                dict(material=k,positions=ps,uv=uv) for k,(ps,uv) in sorted(batch.items())]
    used = {m["material"] for group in groups.values() for m in group}
    return dict(schema="world-three-teach2-south/v1", owner=TEACH2, groups=groups, seat_m=seat,
                storeys_m=floors, form_ranges_m=extents, notch=receipt, entrances=conf["entrances"],
                **(dict(wings=wings, wing_basis=conf["wings"]["classification"]) if wings else {}),
                evidence_commit=conf["evidence_commit"], source_ids=conf["source_ids"],
                materials={k:scene.materials[k] for k in sorted(used)})


def south_notch_camera(scene, support):
    # 1233 is a mapped walkable connector. This is a diagnostic render eye only,
    # not the panorama location. No geometry or tuning depends on this eye.
    way = scene.polygon(scene.lookup("ways", "仙林/way/1233"))
    e, n = way.interpolate(2.).coords[0]
    z = support(e,n)+1.62
    return dict(id="teach2-south-notch", position=[e,z,-n],
                target=[e+.001,z+.22,-n-.976], near=.1, far=120,
                viewport=[960,540], vfov=55, crop=[0,0,960,540])

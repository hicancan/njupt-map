"""Round Hall: mapped bodies, with modeled window reveals only on the evidenced south arc."""
import json
from math import hypot

from shapely import orient_polygons

from compile import ROOT
from context import triangulate


HALL = "仙林/圆楼"
AUTHOR = ROOT / "world-three/authors/round_hall.json"
# The bridge portal forms are built separately and must never appear in this mesh.
SHELLS = {
    "入口层": "tile-warm-grey",
    "80": "tile-warm-grey",
    "环廊层": "tile-warm-grey",
    "85": "tile-white",
    "81": "tile-warm-grey",
    "86": "tile-white",
    "82": "facade-oxide-orange",
    "87": "facade-oxide-orange",
    "屋面检修台": "roof-membrane",
    "上廊东端实墙": "tile-warm-grey",
    "湖侧台基": "tile-warm-grey",
    "临湖悬挑平台": "tile-warm-grey",
    "临湖敞廊板": "tile-white",
}


def patch(actor, mat, coords, uv, reverse=False):
    tris = ((0, 1, 2), (0, 2, 3)) if len(coords) == 4 else ((0, 1, 2),)
    actor.setdefault(mat, [[], []])
    for tri in tris:
        for i in tri[::-1] if reverse else tri:
            actor[mat][0].append(tuple(round(c, 6) for c in coords[i]))
            actor[mat][1].append(uv[i])


def wall(actor, mat, a, b, bottom, top, s=0):
    span = hypot(b[0]-a[0], b[1]-a[1])
    if span < .000001 or top - bottom < .000001:
        return
    patch(actor, mat, [(*a, bottom), (*b, bottom), (*b, top), (*a, top)],
          [(s, bottom), (s+span, bottom), (s+span, top), (s, top)])


def lid(actor, mat, poly, z, reverse=False):
    for tri in triangulate(poly):
        patch(actor, mat, [(*p, z) for p in tri], tri, reverse)


def glazing(actor, a, b, low, high, along, config, upper):
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = hypot(dx, dy)

    def at(s, depth=0):
        return (a[0] + s*dx/length - depth*dy/length,
                a[1] + s*dy/length + depth*dx/length)

    if length < .4:
        wall(actor, "tile-warm-grey", a, b, low, high, along)
        return
    # Uncertainty belongs in the appearance recipe, not measured opening or floor data.
    h0 = low + config["lip_m"]
    sill = low + config["top_window_sill_m" if upper else "main_window_sill_m"]
    head = high - config["top_window_head_m" if upper else "main_window_head_m"]
    wall(actor, "tile-white", a, b, low, h0, along)
    wall(actor, "tile-warm-grey", a, b, h0, sill, along)
    wall(actor, "tile-white", a, b, head, high, along)
    inset = config["wall_inset_m"]
    bar = (config["upper_pier_m"] if upper else config["vertical_mullion_m"])/2
    l, r = bar, length-bar
    trim = "tile-white" if upper else "alu-grey"
    wall(actor, trim, a, at(l), sill, head, along)
    wall(actor, trim, at(r), b, sill, head, along+r)
    wall(actor, trim, at(l), at(l, inset), sill, head)
    wall(actor, trim, at(r, inset), at(r), sill, head)
    for z, rev in ((sill, False), (head, True)):
        patch(actor, "tile-white", [(*at(l), z), (*at(r), z), (*at(r, inset), z), (*at(l, inset), z)],
              [(l, 0), (r, 0), (r, inset), (l, inset)], rev)
    middle = sill + (head-sill)*.32
    transom = config["transom_m"]/2
    if upper:
        wall(actor, "glass-blue", at(l, inset), at(r, inset), sill, head, along+l)
    else:
        for material, u, v in (("glass-blue", sill, middle-transom),
                               ("alu-grey", middle-transom, middle+transom),
                               ("glass-dark", middle+transom, head)):
            wall(actor, material, at(l, inset), at(r, inset), u, v, along+l)


def build_hall(scene):
    config = json.loads(AUTHOR.read_bytes())
    owner = config["owner"]
    if owner != HALL:
        raise ValueError("Round Hall recipe must reference its registered body")
    seat = scene.seat(owner)
    recipe = json.loads((ROOT / "twin/buildings/圆楼.json").read_bytes())
    heights = recipe["storeys"]["levels_m"]
    storeys = [0.]
    for height in heights:
        storeys.append(round(storeys[-1]+height, 4))

    groups, volumes = {}, []
    for suffix, material in SHELLS.items():
        entity = f"form/{owner}/{suffix}"
        row = scene.lookup("building_forms", entity)
        p = row["properties"]
        poly = orient_polygons(scene.polygon(row))
        bottom, top = p["base"], p["top"]
        cuts = [bottom, *(z for z in storeys if bottom+.001 < z < top-.001), top]
        loft = suffix in {"入口层", "80", "环廊层"}
        mats = {}
        for ix, ring in enumerate((poly.exterior, *poly.interiors)):
            along = 0.
            for a, b in zip(ring.coords, list(ring.coords)[1:]):
                length = hypot(a[0]-b[0], a[1]-b[1])
                # Local East/North, oriented CCW: +east tangent faces south.
                # The west end wall, lake-facing and north-facing arcs stay neutral.
                south = not ix and length > .1 and (b[0]-a[0])/length > .20
                for lo, hi in zip(cuts, cuts[1:]):
                    if loft and south and hi-lo > 2.6:
                        glazing(mats, a, b, lo+seat, hi+seat, along, config, suffix=="环廊层")
                    else:
                        wall(mats, material, a, b, lo+seat, hi+seat, along)
                along += length
        # Ground body seats and intervals stay registered. Caps keep the upper lip and
        # terraced changes in plan; no extra shell or coplanar ribbon decal is emitted.
        lid(mats, material, poly, top+seat)
        if suffix in {"85", "86", "87", "临湖敞廊板", "临湖悬挑平台"}:
            lid(mats, material, poly, bottom+seat, True)
        groups[entity] = [dict(material=k, positions=ps, uv=uv) for k, (ps, uv) in sorted(mats.items())]
        volumes.append(dict(source_id=entity, base_m=bottom+seat, top_m=top+seat))
    uses = {m["material"] for groups_ in groups.values() for m in groups_}
    return dict(schema="world-three-round-hall/v1", groups=groups, owner=owner, seat_m=seat,
                evidence_commit=config["evidence_commit"], volumes=volumes,
                materials={k: scene.materials[k] for k in sorted(uses)})

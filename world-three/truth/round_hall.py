"""Round Hall: mapped bodies, with modeled window reveals only on the evidenced south arc."""
import json
from math import hypot

from shapely import orient_polygons

from compile import CODE_ROOT, ROOT
from facade_mesh import lid, patch, wall


HALL = "仙林/圆楼"
AUTHOR = CODE_ROOT / "world-three/authors/round_hall.json"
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


def glazing(actor, a, b, low, high, along, config, upper, bay):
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
    regular, pier = config["vertical_mullion_m"], config["upper_pier_m"]
    every = config["gallery_pier_every"]
    left = upper and bay % every == 0
    right = upper and (bay + 1) % every == 0
    l, r = (pier if left else regular)/2, length-(pier if right else regular)/2
    trim = "round-hall-frame"
    wall(actor, "tile-white" if left else trim, a, at(l), sill, head, along)
    wall(actor, "tile-white" if right else trim, at(r), b, sill, head, along+r)
    wall(actor, trim, at(l), at(l, inset), sill, head)
    wall(actor, trim, at(r, inset), at(r), sill, head)
    for z, rev in ((sill, False), (head, True)):
        patch(actor, "tile-white", [(*at(l), z), (*at(r), z), (*at(r, inset), z), (*at(l, inset), z)],
              [(l, 0), (r, 0), (r, inset), (l, inset)], rev)
    # Place the joined rail slightly forward of the glazing, still deep inside
    # the reveal. Segment at the map chords; no decal or extra layer on glass.
    band_depth = inset - .024
    ratios = [config["gallery_rail_height_ratio"]] if upper else config["rail_height_ratios"]
    half = config["transom_m"]/2
    lower = sill
    for factor in ratios:
        height = sill + (head-sill)*factor
        wall(actor, "round-hall-pane", at(l, inset), at(r, inset),
             lower, height-half, along+l)
        wall(actor, trim, at(l, band_depth), at(r, band_depth),
             height-half, height+half, along+l)
        # Thin top/bottom faces fill the change of plane at each rail.
        for z, rev in ((height-half, True), (height+half, False)):
            patch(actor, trim, [(*at(l, band_depth), z), (*at(r, band_depth), z),
                                (*at(r, inset), z), (*at(l, inset), z)],
                  [(l, 0), (r, 0), (r, .024), (l, .024)], rev)
        lower = height+half
    wall(actor, "round-hall-pane", at(l, inset), at(r, inset), lower, head, along+l)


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
            bay = 0
            for a, b in zip(ring.coords, list(ring.coords)[1:]):
                length = hypot(a[0]-b[0], a[1]-b[1])
                # Local East/North, oriented CCW: +east tangent faces south.
                # The west end wall, lake-facing and north-facing arcs stay neutral.
                south = not ix and length > .1 and (b[0]-a[0])/length > .20
                for lo, hi in zip(cuts, cuts[1:]):
                    if loft and south and hi-lo > 2.6:
                        glazing(mats, a, b, lo+seat, hi+seat, along, config, suffix=="环廊层", bay)
                    else:
                        wall(mats, material, a, b, lo+seat, hi+seat, along)
                if south and length >= .4:
                    bay += 1
                along += length
        # Ground body seats and intervals stay registered. Caps keep the upper lip and
        # terraced changes in plan; no extra shell or coplanar ribbon decal is emitted.
        lid(mats, material, poly, top+seat)
        if suffix in {"85", "86", "87", "临湖敞廊板", "临湖悬挑平台"}:
            lid(mats, material, poly, bottom+seat, True)
        groups[entity] = [dict(material=k, positions=ps, uv=uv) for k, (ps, uv) in sorted(mats.items())]
        volumes.append(dict(source_id=entity, base_m=bottom+seat, top_m=top+seat))
    uses = {m["material"] for groups_ in groups.values() for m in groups_}
    materials = {**scene.materials, **config["finishes"]}
    return dict(schema="world-three-round-hall/v1", groups=groups, owner=owner, seat_m=seat,
                evidence_commit=config["evidence_commit"], volumes=volumes,
                materials={k: materials[k] for k in sorted(uses)})

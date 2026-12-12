"""The upper returns over the two ends of an existing, lower portal.

All dimensions here are relative to the two mapped roof planes and the
outermost shaft files. A game can request the omitted *lower* roof where its
one-interval raster has had to keep only the upper gallery.
"""
from dataclasses import dataclass
from math import ceil, hypot

from shapely.affinity import affine_transform
from shapely.geometry import Point, box, shape
from twinview_compile.mesh import Part, cylinder, flat, walls

from .gateway_scene import plan_frame, portal_specs


@dataclass
class WingFrame:
    name: str
    owner: str
    parts: dict
    bodies: list


def wing_frames(root, layers, local, *, quantized=False):
    for spec in portal_specs(root).values():
        if "wings" not in spec:
            continue
        style = spec["wings"]
        ids = (spec["shafts"], spec["canopy"], style["upper_plate"], style["adjacent_roof"])
        forms = {f["properties"]["id"]: (local(shape(f["geometry"])), f["properties"])
                 for f in layers["building_forms"] if f["properties"]["id"] in ids}
        if len(forms) != len(ids):
            raise ValueError("portal wings need four distinct mapped supports")
        yield wing_frame(spec, *[forms[k] for k in ids], quantized=quantized)


def wing_frame(spec, shafts, lower, gallery, neighbor, *, quantized=False):
    s = spec["wings"]
    beams, frame = plan_frame(lower[0], long_axis=True)
    posts = list(shafts[0].geoms)
    c, _, a, _, cx, cy = frame

    def u(pt):
        return c*(pt.x-cx) + a*(pt.y-cy)

    def plan(*uv):
        return affine_transform(box(*uv), frame)

    def surface(row, k):
        height = row[1][k]
        return round(height) if quantized else height

    low, top = surface(lower, "base"), surface(lower, "top")
    high, crown = surface(gallery, "base"), surface(gallery, "top")
    west_roof = surface(neighbor, "top")
    left, near, _, far = beams.bounds
    axes = sorted(u(p.centroid) for p in posts)
    if (len(axes) != 8 or not low < top < west_roof < high < crown
            or any(abs(x-y) > .1 for x,y in zip(axes[::2], axes[1::2]))):
        raise ValueError("portal requires paired posts and two separated eaves")
    stations = [(x+y)*.5 for x,y in zip(axes[::2], axes[1::2])]
    outer, east = stations[0], stations[-1]
    edge = outer+s["west_over_plate_m"]
    end = edge-s["west_width_m"]
    corners = list(gallery[0].minimum_rotated_rectangle.exterior.coords)
    half = min(hypot(x-y, z-w) for (x,z),(y,w) in zip(corners,corners[1:]))/2
    west = plan(end, -half, edge, half)
    if not (near > -half and far < half and left > end
            and outer < edge < stations[1] and 0 < s["radius_m"]*2 < s["pair_spacing_m"]):
        raise ValueError("portal return intrudes into the open central span")

    out = WingFrame(spec["id"], spec["owner"], {}, [])

    def part(key):
        name = s[key]
        return out.parts.setdefault(name, Part(name))

    def slab(foot, bottom, height):
        walls(part("skin"), foot, bottom, height, occlude_foot=False)
        flat(part("shade"), foot, bottom, up=False)
        flat(part("cap"), foot, height)
        out.bodies.append((foot, bottom, height))

    slab(west, high, crown)
    # Restore the bearing under the raised east plate, not a slab inside a
    # classroom. The map already contains it; only the raster loses it.
    if quantized:
        lost = lower[0].intersection(gallery[0])
        if lost.is_empty or lost.geom_type != "Polygon" or not lost.is_valid:
            raise ValueError("no mapped lower bearing beneath the high roof")
        slab(lost, low, top)

    def post(x, y, start, bearing, roof):
        point = affine_transform(Point(x,y), frame)
        r = s["radius_m"]
        footprint = point.buffer(r, quad_segs=4)
        if not (bearing.covers(footprint) and roof.covers(footprint)):
            raise ValueError("upper post lacks its roof or base")
        cylinder(part("posts"), point.x, point.y, r, start, high, 16, False)
        out.bodies.append((footprint, start, high))

    # Two short pairs above each outboard file. On the west, the long end
    # also bears on the existing teaching block, not on the ground below.
    for side in (-1, 1):
        v = side*(far-near)*.39
        for station, sign, roof in ((outer,-1,west), (east,1,gallery[0])):
            for delta in (0, s["pair_spacing_m"]):
                post(station+sign*delta, v, top, lower[0], roof)
        post(end+s["roof_column_inset_m"], v, west_roof, neighbor[0], west)

    # Two narrow slatted fields above the west roof; dark channels below
    # them read as shadows rather than cut-through pits in a walkable roof.
    length = half*1.53
    for dx in (-.15, .15):
        centre = (end+edge)/2 + dx*(edge-end)
        r = (edge-end)*.13
        strip = plan(centre-r, -length/2, centre+r, length/2)
        flat(part("shade"), strip, crown+.015)
        count = ceil(length/spec["underside"]["rib_pitch_m"])
        for i in range(count):
            v = ((i+.5)/count-.5)*length
            slat = plan(centre-r+.1, v-.20, centre+r-.1, v+.20)
            flat(part("slats"), slat, crown+.04)

    # Divide each lower slatted bank with a longitudinal beam, without
    # raising the leading edge, lettering or the lintel above the passage.
    for u0, u1 in (stations[:2], stations[2:]):
        mid, r = (u0+u1)/2, s["spine_width_m"]/2
        spine = plan(mid-r, near+.2, mid+r, far-.2)
        depth = spec["underside"]["carrier_drop_m"]
        walls(part("shade"), spine, low-depth, low, occlude_foot=False)
        flat(part("shade"), spine, low-depth, up=False)
    # The metal sleeves use the mapped circular cladding, not wider posts.
    n = s["shaft_courses"]
    if type(n) is not int or not 1 < n <= 10 or not 0 < s["shaft_joint_m"] < .10:
        raise ValueError("invalid portal cladding joints")
    for p in posts:
        r = p.exterior.distance(p.centroid)
        x, z = p.centroid.coords[0]
        for j in range(1, n):
            elevation = j * shafts[1]["top"]/n
            cylinder(part("shade"), x, z, r+.026, elevation, elevation+s["shaft_joint_m"], 12, False)
    return out

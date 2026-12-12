"""The mapped outdoor approach to the independent large-lecture-room block."""
from math import hypot

from shapely.geometry import LineString, Point


OWNER = "仙林/特大教室"
ENTRY = OWNER + "/entrance/02"
DOOR_SPUR = "仙林/way/4061"
# Service branch to the east sidewalk; then north to the junction and back
# west on the registered pedestrian court. Do not use a direct line to the room.
WAY_NUMBERS = ("1247","1248","1249","0533","0532","0531","0530","0529","1264","1263")
WAYS = tuple("仙林/way/"+n for n in WAY_NUMBERS)


def trace(scene):
    coords = []
    classes = []
    for key in WAYS:
        f = scene.lookup("ways", key)
        g = scene.polygon(f)
        pts = list(g.coords)
        kind = f["properties"]["kind"]
        if kind not in ("service", "pedestrian"):
            raise ValueError("lecture court route no longer follows mapped outdoor segments")
        classes.append((key,kind,round(g.length,6)))
        if coords:
            end = Point(coords[-1])
            if end.distance(Point(pts[-1])) < .001:
                pts.reverse()
            if end.distance(Point(pts[0])) > .001:
                raise ValueError("lecture court route edges do not join")
            pts = pts[1:]
        coords.extend(pts)
    # Stop before the entrance-only spur, which is registered but unverified.
    door = scene.polygon(scene.lookup("entrances", ENTRY))
    spur = scene.polygon(scene.lookup("ways", DOOR_SPUR))
    if spur.hausdorff_distance(LineString([coords[-1],door.coords[0]])) > .001:
        raise ValueError("lecture court endpoint must stay at the outdoor fork")
    return LineString(coords), classes, door, spur


def outline(scene):
    building = scene.lookup("buildings", OWNER)
    plan = scene.polygon(building)
    if building["properties"]["role"] != "auxiliary":
        raise ValueError("registered large lecture block identity changed")
    low, roof = [scene.lookup("building_forms",f"form/{OWNER}/{i}") for i in ("410","411")]
    maps = [scene.polygon(f) for f in (low,roof)]
    seat = scene.seat(OWNER)
    if not maps[0].equals(maps[1]) or maps[0].intersection(plan).area/plan.area < .98:
        raise ValueError("lecture shell and roof do not match registered outer block")
    forms = {f["properties"]["id"]:[
        f["properties"]["base"],f["properties"]["top"]] for f in (low,roof)}
    return dict(entity=OWNER, role="auxiliary", levels=building["properties"]["levels"],
                footprint_area_m2=round(plan.area,3), seat_m=seat,
                map_proxy_height_m=building["properties"]["height_m"], form_ranges_m=forms,
                appearance="existing floor-guide proxy; no facade, entrance or hall survey")


def station(name, start, end, support):
    e,n = start
    dx, dn = end[0]-e,end[1]-n
    h = support(e,n)+1.62
    size = hypot(dx,dn)
    return dict(id=name,position=[e,h,-n],target=[e+dx/size,h,-n-dn/size],
                near=.1,far=140,viewport=[960,540],vfov=60,crop=[0,0,960,540])

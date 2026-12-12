"""Evidence-bound paint stations in the same local metric frame as the map."""
from dataclasses import dataclass
import json
import math
from shapely.geometry import LineString, Polygon

PAINT = "road-marking-white"


@dataclass(frozen=True)
class Crossing:
    key: str
    axis: LineString
    stripes: tuple
    grade_radius: float
    joins: tuple
    publish_paint: bool
    grade_join: Polygon | None = None


def crossing(row, anchors):
    x0, z0 = anchors[row["anchor"]]
    starts, ends = (tuple((x0+dx, z0+dz)) for dx, dz in row["ends_m"])
    m = row["fraction"]
    width, paint, radius = (row[k] for k in ("span_m", "paint_m", "dry_grade_radius_m"))
    coords = (*starts, *ends, width, paint, radius, *m)
    if (not all(math.isfinite(v) for v in coords) or not 0 < paint < width < 10
            or not 2 < radius <= 15 or not 2 <= len(m) <= 256 or m[0]!=0 or m[-1]!=1
            or any(a >= b for a,b in zip(m,m[1:]))):
        raise ValueError("invalid crossing dimensions or station order")
    axis = LineString([starts, ends])
    if not 1 < axis.length <= 120:
        raise ValueError("crossing length outside local bounds")
    x1, z1 = ends
    dx, dz = x1-starts[0], z1-starts[1]
    sx, sz = dz*width/(2*axis.length), -dx*width/(2*axis.length)
    bars = []
    for f in m:
        p = axis.interpolate(f, normalized=True)
        bars.append(LineString([(p.x-sx,p.y-sz),(p.x+sx,p.y+sz)]).buffer(paint/2,cap_style="flat"))
    ties = tuple(row.get("dry_tie_ways", ()))
    if len(ties) != len(set(ties)):
        raise ValueError("crossing has duplicate approach ties")
    publish_paint = row.get("publish_paint", True)
    if type(publish_paint) is not bool:
        raise ValueError("crossing paint publication must be boolean")
    grade_join = None
    if "dry_grade_join_m" in row:
        ring = row["dry_grade_join_m"]
        if (not isinstance(ring,list) or not 3 <= len(ring) <= 128 or
                any(not isinstance(p,list) or len(p)!=2 or
                    any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in ring)):
            raise ValueError("invalid dry joint footprint")
        grade_join = Polygon([(x0+x,z0+z) for x,z in ring])
        if (not grade_join.is_valid or not 1 <= grade_join.area <= 128 or
                not axis.buffer(radius).covers(grade_join)):
            raise ValueError("dry joint lies outside evidenced crossing grade")
    return Crossing(row["id"],axis,tuple(bars),radius,ties,publish_paint,grade_join)


def authored_crossings(root, layers, local):
    from shapely.geometry import shape
    file = root / "twin/landscape/road-markings.json"
    if not file.is_file():
        return
    data = json.loads(file.read_bytes())
    if data.get("version") != 1:
        raise ValueError("unexpected road marking version")
    anchors = {}
    for f in layers["places"]:
        if f["geometry"] and f["geometry"]["type"] == "Point":
            p = local(shape(f["geometry"]))
            anchors[f["properties"]["id"]] = (p.x,p.y)
    seen = set()
    for row in data["crossings"]:
        item = crossing(row,anchors)
        if item.key in seen:
            raise ValueError(f"duplicate marking {item.key}")
        seen.add(item.key)
        yield item

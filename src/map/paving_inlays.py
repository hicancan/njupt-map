"""Resolve author paving decor on a named stone panel, not a new ground layer.

All faces are flat 2D material partitions in authored local metres. This
resolver decides neither the actual support nor how a runtime does depth bias.
"""
from dataclasses import dataclass
import json
import math

from shapely.affinity import rotate, translate
from shapely.geometry import Point, box, shape
from shapely.ops import unary_union


@dataclass(frozen=True)
class Panel:
    key: str
    surface: str
    footprint: object
    faces: tuple


def panel(spec, *, layers, local, materials):
    sp, key = spec["surface"], spec["id"]

    def resolve(layer, ident):
        match = [local(shape(x["geometry"])) for x in layers[layer]
                 if x["properties"]["id"] == ident]
        if len(match) != 1:
            raise ValueError(f"{key}: expected one authored {layer} for {ident}")
        return match[0]

    target = resolve("surfaces", sp)
    anchor = resolve("places", spec["anchor"])
    if anchor.geom_type != "Point":
        raise ValueError(f"{key}: invalid location anchor")
    ex, nz = spec["offset_east_north_m"]
    x0, y0, x1, y1 = spec["extent_m"]
    reserve, step, width, angle = (spec[name] for name in
        ("edge_reserve_m", "pitch_m", "band_m", "east_ccw_deg"))
    mats = tuple(spec[k] for k in ("field_material", "band_material", "cross_material"))
    if (not all(math.isfinite(x) for x in (ex,nz, x0,y0,x1,y1,reserve,step,width,angle))
            or not (0 < x1-x0 <= 24 and 0 < y1-y0 <= 24 and 0 < width < .3*step and
                    .5 <= step <= 6 and .5 <= reserve <= 2)
            or len(set(mats)) != 3 or any(m not in materials for m in mats)):
        raise ValueError(f"{key}: invalid inlay dimensions or materials")
    cx, cy = anchor.x+ex, anchor.y+nz
    origin = Point(cx, cy)
    # A MultiPolygon host may contain several unrelated paving arms; take
    # just the connected patch with this observed joint, not the whole site.
    hosts = [p for p in getattr(target, "geoms", (target,)) if p.covers(origin)]
    if len(hosts) != 1:
        raise ValueError(f"{key}: observed inlay does not meet its mapped support")
    uv = rotate(translate(hosts[0], xoff=-cx, yoff=-cy), -angle, origin=(0,0))
    footprint = uv.buffer(-reserve).intersection(box(x0,y0,x1,y1))
    if footprint.is_empty or not footprint.is_valid:
        raise ValueError(f"{key}: reserve leaves no supported area")
    half = width/2
    cols = unary_union([box(i*step-half,y0,i*step+half,y1)
                       for i in range(math.floor(x0/step),math.ceil(x1/step)+1)])
    rows = unary_union([box(x0,j*step-half,x1,j*step+half)
                       for j in range(math.floor(y0/step),math.ceil(y1/step)+1)])
    bands = footprint.intersection(cols.union(rows))
    crosses = footprint.intersection(cols.intersection(rows))
    faces = tuple(zip(mats,(footprint.difference(bands),bands.difference(crosses),crosses)))
    if not all(g.area > 0 for _, g in faces):
        raise ValueError(f"{key}: inlay loses a stone role inside the permitted extent")
    def world(g):
        return translate(rotate(g,angle,origin=(0,0)),xoff=cx,yoff=cy)
    return Panel(key, sp, world(footprint), tuple((m,world(g)) for m,g in faces))


def panels(root, layers, local, materials):
    """Read the versioned source, retaining the named stone carrier."""
    path = root / "twin/landscape/paving-inlays.json"
    if not path.is_file():
        return
    table = json.loads(path.read_bytes())
    if table.get("format") != "map-paving-inlay/1":
        raise ValueError("unknown paving inlay format")
    seen = set()
    for spec in table["panels"]:
        result = panel(spec, layers=layers, local=local, materials=materials)
        if result.key in seen:
            raise ValueError(f"duplicate paving inlay {result.key}")
        seen.add(result.key)
        yield result

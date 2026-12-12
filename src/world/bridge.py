"""Compile the registered lake crossing above the lake, not into its heightfield."""
import json
import math
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.ops import substring

from src.map.authored import load_layers, project_local
from .format import MISSING, read_planes
from .grid import Grid

# Bit order shared with bridge.lua; all boundary faces, including inside corners.
SIDES = ((1, 0), (0, 1), (-1, 0), (0, -1))
TICKS = 8


def plan(axis, check, lake, spec, grid, planes, blocked):
    if axis.hausdorff_distance(check) > .2:
        raise ValueError("bridge no longer aligned with the checked way")
    wet = axis.intersection(lake)
    if wet.geom_type != "LineString" or wet.length < 10:
        raise ValueError("bridge needs one continuous lake span")
    a, b = sorted(axis.project(Point(q)) for q in (wet.coords[0], wet.coords[-1]))
    ext = spec["extension_m"]
    start, end = a-ext, b+ext
    if start <= 0 or end >= axis.length or ext < 3:
        raise ValueError("bridge needs dry approaches on both sides")
    span = substring(axis, start, end)
    half = spec["deck_m"]/2
    road = spec["carriage_m"]/2
    footprint = span.buffer(half, cap_style="flat")
    cells = {}
    banks, levels = set(), set()
    for j, i in zip(*grid.mask(footprint).nonzero()):
        x, z = int(grid.x0+i), int(grid.z0+j)
        point = Point(x+.5, z+.5)
        d = axis.project(point)
        bed, water = (int(planes[k][j, i]) for k in ("ground", "water"))
        if planes["building"][j, i] or (x, z) in blocked:
            raise ValueError(f"bridge conflicts with another host at {x},{z}")
        if (water != MISSING) != lake.contains(point):
            raise ValueError("lake no longer matches packed water")
        (banks if water == MISSING else levels).add(bed if water == MISSING else water)
        cells[x, z] = (d, point.distance(axis), bed, water)
    # In the metre raster the adjacent road and water currently quantise to
    # the same height. Never silently fill a lake or grade over a changed bank.
    if len(banks) != 1 or banks != levels:
        raise ValueError("verify bridge landing and lake datums")
    datum = banks.pop()
    slab = math.ceil(spec["deck_thickness_m"]*TICKS)
    freeboard = slab+1
    if freeboard > ext or not 0 < road < half:
        raise ValueError("insufficient bridge ramp or shoulder")
    posts = math.ceil((b-a+2)/spec["post_spacing_m"])
    piers = [a+u*(b-a) for u in spec["pier_fractions"]]
    # One square column on each side of each bent. Only these columns
    # displace water. The slab, gaps between the columns and lake stay separate.
    footings = set()
    for d in piers:
        p, q = axis.interpolate(d-.2), axis.interpolate(d+.2)
        angle = math.atan2(q.y-p.y, q.x-p.x)
        c = axis.interpolate(d)
        for side in (-1, 1):
            offset = side*(road-.55)
            key = math.floor(c.x-math.sin(angle)*offset), math.floor(c.y+math.cos(angle)*offset)
            if key not in cells or cells[key][3] == MISSING or key in footings:
                raise ValueError("pier must seat in the lake below the bridge")
            footings.add(key)
    columns, tops = [], {}
    for (x, z), (d, offset, bed, water) in cells.items():
        ramp = min(1., (d-start)/ext, (end-d)/ext)
        t = min(1., max(0., (d-a)/(b-a)))
        ticks = round(freeboard*ramp + TICKS*spec["arch_rise_m"]*math.sin(math.pi*t)**2)
        if ticks < 0 or ticks > 12 or (water != MISSING and ticks < freeboard):
            raise ValueError("bridge deck exits node range or meets water")
        tops[x, z] = ticks
        if not ticks:
            continue
        edges = 0
        if a-1 <= d <= b+1:
            for n, (dx, dz) in enumerate(SIDES):
                if (x+dx, z+dz) not in cells:
                    edges |= 1 << n
        pitch = (d-a+1)*posts/(b-a+2)
        post = int(edges != 0 and abs(pitch-round(pitch)) <= .19)
        pier = (x, z) in footings
        # dry aprons and embedded post heads sit directly on the underlying node
        depth = ticks if water == MISSING or pier else slab
        columns.append([x, z, ticks, depth, int(offset <= road), edges, post, bed if pier else 0])
    for (x, z), h in tops.items():
        for dx, dz in SIDES:
            n = (x+dx, z+dz)
            if n in tops and abs(h-tops[n]) > 1:
                raise ValueError("bridge edge exceeds one eighth metre")
            if n not in tops and h > 1 and cells[x, z][0] not in (a, b):
                # The open end of every driveable lane must reach the original road.
                if cells[x, z][1] < half-1 and (cells[x, z][0] < a or cells[x, z][0] > b):
                    raise ValueError("unseated bridge approach")
    return dict(version=1, datum=datum, rail_h=spec["rail_h_m"], materials=spec["materials"],
                columns=columns)


def build_bridge(root: Path, mod: Path, header):
    spec = json.loads((root/"twin/landscape/world-context.json").read_bytes())["bridge"]
    ids = [spec[k] for k in ("way", "approach_check_way", "water")]
    layers = load_layers(root, names=("ways", "waters"))
    geoms = {f["properties"]["id"]: project_local(shape(f["geometry"]), header["origin_easting_northing"])
             for group in layers.values() for f in group if f["properties"]["id"] in ids}
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    planes = read_planes(mod/"campus.bin", grid.width, grid.height)
    finished = json.loads((mod/"finished.json").read_bytes())
    trees = json.loads((mod/"vegetation.json").read_bytes())
    blocked = {(x,z) for x,z,*_ in finished["columns"]} | {(x,z) for x,_,z,*_ in trees["anchors"]}
    deck = plan(*(geoms[k] for k in ids), spec, grid, planes, blocked)
    (mod/"bridge.json").write_text(json.dumps(deck, separators=(",", ":"))+"\n", encoding="utf-8")

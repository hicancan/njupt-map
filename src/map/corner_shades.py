"""Open, two-tier sunshades on the returns of an existing capped wing."""
from dataclasses import dataclass
import json

from shapely.geometry import LineString, shape
from twinview_compile.mesh import Part, box


@dataclass(frozen=True)
class CornerShade:
    key: str
    owner: str
    parts: dict


def corner_shades(root, layers, local, materials, *, quantized=False):
    forms = {f["properties"]["id"]: f for f in layers["building_forms"]}
    for path in sorted((root / "twin/landscape/corner-shades").glob("*.json")):
        spec = json.loads(path.read_bytes())
        wall, cap = (forms[spec[k]] for k in ("wall", "cap"))
        w, c = wall["properties"], cap["properties"]
        if (spec["building"] != w["building"] or w["building"] != c["building"]
                or w["base"] or w["top"] != c["base"] or c["top"] <= c["base"]
                or not shape(wall["geometry"]).equals(shape(cap["geometry"]))):
            raise ValueError("corner shade requires the matching wing and roof")
        # The positive cap in the voxel grid always spans at least one cell.
        roof = max(round(c["base"]) + 1, round(c["top"]), 3) if quantized else c["top"]
        yield assemble(spec, local(shape(wall["geometry"])), roof, materials, quantized=quantized)


def assemble(spec, outline, roof, materials, *, quantized):
    corner, bays = spec["corner"], spec["bays"]
    depth, beam, rib, drop = (spec[k + "_m"] for k in ("depth", "beam", "rib", "drop"))
    blades = spec["blade_count"]
    finishes = spec["finishes"]
    if (corner not in ("SW", "SE", "NW", "NE") or len(bays) != 2
            or any(type(n) is not int or not 3 <= n <= 32 for n in (*bays, blades))
            or not (.3 <= beam <= .9 and .2 <= rib < beam < depth / 2 <= 1.6
                    and 2.2 <= drop < roof - 7.4 and (drop - beam) / blades > .14)
            or set(finishes) != {"beam", "rib", "recess", "blade", "pane"}
            or not set(finishes.values()) <= set(materials)):
        raise ValueError("invalid corner shade dimensions or finishes")
    # Positive local X/Y go from the shared corner into the two wall runs.
    x0, y0, x1, y1 = outline.bounds
    sx, sy = (1 if "W" in corner else -1), (1 if "S" in corner else -1)
    x, y = (x0 if sx == 1 else x1), (y0 if sy == 1 else y1)
    spans = (x1 - x0, y1 - y0)
    for side, length in enumerate(spans):
        dx, dy = ((length - .10, .06) if side == 0 else (.06, length - .10))
        if not outline.covers(LineString([(x + sx*.06, y + sy*.06),
                                          (x + sx*dx, y + sy*dy)])):
            raise ValueError("corner shade requires two continuous outer wall runs")
    if quantized:
        x, y = round(x), round(y)
        spans = (round(x1) - round(x0), round(y1) - round(y0))

    parts = {}
    lower = roof - drop
    for side, (length, count) in enumerate(zip(spans, bays, strict=True)):
        pitch = length / count
        if not 1.2 <= pitch <= 2.6:
            raise ValueError("corner shade bays do not fit the host")

        def member(role, a, b, back, front, low, high):
            # a,b run along a facade; depth is positive towards the street.
            u, v = (a, b), (-front, -back)
            if side:
                u, v = v, u
            left, right = sorted(x + sx*t for t in u)
            near, far = sorted(y + sy*t for t in v)
            mat = finishes[role]
            box(parts.setdefault(mat, Part(mat)), left, near, low, right, far, high,
                bottom=True)

        # One closed corner on each tier. The remaining soffit is *empty*
        # between the short ribs: no textured slab, floor or perimeter railing.
        for top in (lower, roof):
            if not side:
                member("beam", -depth, 0, 0, depth, top-beam, top)
            for i in range(count):
                start, end = pitch*i, pitch*(i+1)
                member("beam", start, end, depth-.38, depth, top-beam, top)
                member("rib", end-rib, end, -.04, depth-.38, top-beam-.40, top-.08)
            member("beam", 0, length, -.04, .24, top-beam, top)
        # Louver blades sit well behind both noses. Keep the shaded surface
        # continuous around the corner, not an open gallery with a guard rail.
        member("recess", -.09 if not side else 0, length, -.04, .09, lower, roof-beam)
        for j in range(blades):
            h = lower + (j+.5) * (drop-beam) / blades
            member("blade", -.27 if not side else 0, length, .09, .27, h-.055, h+.055)

        # Slender lights and deep piers, with a separate row of clerestories.
        sill, transom, head = 1.55, lower-2.80, lower-beam
        # Set the window heads back behind the structural ribs. The masonry
        # piers meet the clerestory lintel, below the sides of the brackets.
        member("blade", 0, length, -.04, .075, head-.42, head)
        head -= .42
        for i in range(count):
            a, b = i*pitch, (i+1)*pitch
            member("pane", a, b, -.03, .055, sill, head)
            member("beam", a, a + pitch*.675, .055, .155, sill, head)
            member("rib", a, b, .055, .20, transom-.48, transom+.48)
            member("blade", a+pitch*.675, b, .055, .09, 3.82, 3.95)
        member("beam", length-.16, length, .055, .155, sill, head)
    return CornerShade(spec["id"], spec["building"], parts)

"""Glass edge guards on the mapped library stair. East is uphill.

University gallery 02 / 03 and the 2016 staircase photo show two slim metal
handrails, light tinted infills and no centre rail. Fit the exposed cheeks
only. Heights, sections and three-tread post rhythm are visual estimates.
"""
from math import cos, hypot, isclose, pi, sin

FINISHES = {
    "rail-satin": dict(base_color="#D8D7CB", roughness=.34, metallic=.48),
    "rail-glass": dict(base_color="#BDC99C", roughness=.19, metallic=.05, opacity=.49),
}


def _sweep(fabric, material, a, b, section):
    """Closed member between plumb cuts, section CCW in north/up at each end."""
    start = len(fabric.xyz)
    n = len(section)
    for x, y, z in (a, b):
        fabric.xyz.extend((x, y+v, z+w+fabric.ground) for v, w in section)
    face = fabric._face
    face(material, tuple(reversed(range(start, start+n))))
    face(material, tuple(range(start+n, start+2*n)))
    for i in range(n):
        j, k = start+i, start+(i+1) % n
        face(material, (j, k, k+n, j+n))


def _front(ring, north):
    """First actual masonry crossing, not the setback glazing or the landing."""
    return min(x+(X-x)*(north-y)/(Y-y)
               for (x, y, _), (X, Y, _) in zip(ring, ring[1:]+ring[:1])
               if min(y, Y) <= north < max(y, Y))


def build_guards(fabric, spec, profile, transition):
    lips = spec["entry_lips_enu"][profile["entry_transition"]]
    crown, = spec["forms"][profile["crown"]]["footprint_enu"]
    if (transition["facing"] != "W" or len(lips) != transition["count"]
            or transition["id"] != profile["entry_transition"] or len(lips) < 2):
        raise ValueError("Expected a complete west stair profile")
    toe, south, first = lips[0][0]
    north = lips[0][1][1]
    run, rise = transition["run_m"], transition["rise_m"]
    for i, row in enumerate(lips):
        for (x, y, z), edge in zip(row, (south, north), strict=True):
            if (not isclose(x, toe+i*run, abs_tol=1e-6) or not isclose(y, edge, abs_tol=1e-6)
                    or not isclose(z-fabric.ground, (i+1)*rise, abs_tol=1e-6)):
                raise ValueError("West stair lips no longer align with the flight")

    slope = rise/run
    # Elliptical plumb cuts give a circular grip normal to the incline.
    grip = [(.036*cos(t*pi/4), .036*hypot(1, slope)*sin(t*pi/4)) for t in range(8)]
    glass = [(-.009, .064), (.009, .064), (.009, .92), (-.009, .92)]
    steel = "rail-satin"
    for side, edge in ((-1, south), (1, north)):
        y = edge + side*.045
        end = _front(crown, y)
        if not lips[-1][0][0] <= end <= lips[-1][0][0]+run:
            raise ValueError("Expected masonry at the last exposed tread")

        def at(x, h=0.):
            return x, y, first-fabric.ground+(x-toe)*slope+h

        _sweep(fabric, steel, at(toe, .95), at(end, .95), grip)
        uprights = []
        for row in lips[::3]:
            x, _, top = row[0]
            x += run/3
            z = top-fabric.ground
            # Side-mounted saddle, flush to the vertical stone below each
            # selected tread. No base plates on top of the walking surface.
            a, b = sorted((edge, y+side*.075/2))
            fabric.box(steel, x-.056, a, z-.126, x+.056, b, z-.018)
            fabric.box(steel, x-.025, y-.025, z-.084, x+.025, y+.025, at(x, .933)[2])
            uprights.append(x)
        # Close against the stone jamb before the central landing. A full
        # landing-length extension would pass through the existing wall.
        fabric.box(steel, end-.05, y-.025, at(end, .044)[2], end, y+.025, at(end, .906)[2])
        uprights.append(end-.025)
        for a, b in zip(uprights, uprights[1:]):
            _sweep(fabric, "rail-glass", at(a+.025), at(b-.025), glass)

"""The first frame retains terraces and courtyards but omits sub-metre facade relief."""
from shapely import normalize, union_all

from .mesh import Part, flat, walls

# Below a pixel for a building seen from ~1 km with a 60 degree, 1080p view.
OUTLINE_TOLERANCE_M = .65


def coarse_parts(masses, wall, roof, *, clearance_soffit=False):
    # A cap and the supporting prism commonly share their entire outline. Extruding them
    # separately stores a hidden roof and a second set of walls for the final 30–40 cm.
    columns = {}
    for polygon, base, top in masses:
        key = normalize(polygon).wkb
        columns.setdefault(key, (polygon, []))[1].append((base, top))

    by_height = {}
    for polygon, intervals in columns.values():
        merged = []
        for base, top in sorted(intervals):
            if merged and base <= merged[-1][1] + 1e-6:
                merged[-1][1] = max(top, merged[-1][1])
            else:
                merged.append([base, top])
        for base, top in merged:
            by_height.setdefault((base, top), []).append(polygon)

    parts = {}
    for (base, top), pieces in sorted(by_height.items()):
        shape = union_all(pieces).simplify(OUTLINE_TOLERANCE_M, preserve_topology=True)
        for poly in getattr(shape, 'geoms', [shape]):
            if poly.geom_type == 'Polygon' and poly.area > 0:
                walls(parts.setdefault(wall, Part(wall)), poly, base, top)
                flat(parts.setdefault(roof, Part(roof)), poly, top)
                if clearance_soffit and base > .01:
                    flat(parts[wall], poly, base, up=False)
    return parts

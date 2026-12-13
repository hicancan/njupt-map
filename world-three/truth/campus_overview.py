"""Small map-derived visual-only mesh for a whole-campus overview, never walking support."""
from math import ceil, floor
import numpy as np
from scipy.ndimage import gaussian_filter
from shapely.geometry import box
from shapely import get_parts, orient_polygons
from context import Mesh, triangulate
from src.world.format import MISSING

MATERIAL = ("grass", "grass", "paving-grey", "concrete-light", "asphalt",
            "paving-grey", "granite-grey", "water")


def overview(scene, bounds):
    w, n, e, s = bounds
    grid_x = np.linspace(w, e, ceil((e-w)/24) + 1)
    grid_z = np.linspace(n, s, ceil((s-n)/24) + 1)
    raw, water = (scene.planes[key] for key in ("ground", "water"))
    levels = gaussian_filter(np.where(water == MISSING, raw, water).astype(float), 2)
    h = scene.header

    def at(x, z):
        xi = min(h["w"] - 1, max(0, floor(x) - h["x0"]))
        yi = min(h["h"] - 1, max(0, floor(-z) - h["z0"]))
        return yi, xi

    def elevation(x, z):
        return round(float(levels[at(x, z)]) + .5, 3)

    mesh = Mesh()
    for z, Z in zip(grid_z[:-1], grid_z[1:], strict=True):
        for x, X in zip(grid_x[:-1], grid_x[1:], strict=True):
            raw_pts = ((x, Z), (X, Z), (X, z), (x, z))
            pts = [(round(wx, 3), -round(wz, 3), elevation(wx, wz)) for wx, wz in raw_pts]
            for ids in ((0, 1, 2), (0, 2, 3)):
                cx = sum(raw_pts[i][0] for i in ids) / 3
                cz = sum(raw_pts[i][1] for i in ids) / 3
                mat = MATERIAL[int(scene.planes["surf"][at(cx, cz)])]
                mesh.face(mat, *(pts[i] for i in ids))

    # One coarse silhouette per campus building. The streamed forms, not
    # these generalized visual-only casts, are the fidelity/walking asset.
    envelope = box(w, -s, e, -n)
    for f in scene.layers["buildings"]:
        p = f["properties"]
        solid = scene.polygon(f).intersection(envelope).simplify(1.25, preserve_topology=True)
        foot = scene.seat(p["id"])
        cap = round(foot + float(p["height_m"]), 3)
        for poly in get_parts(orient_polygons(solid)):
            if poly.is_empty or poly.geom_type != "Polygon":
                continue
            for tri in triangulate(poly):
                mesh.face("roof-membrane", *((round(x, 3), round(y, 3), cap) for x, y in tri))
            for ring in (poly.exterior, *poly.interiors):
                xy = [(round(x, 3), round(y, 3)) for x, y in ring.coords]
                for a, b in zip(xy[:-1], xy[1:], strict=True):
                    if a == b:
                        continue
                    mesh.face("concrete-light", (*a, foot-.5), (*b, foot-.5), (*b, cap))
                    mesh.face("concrete-light", (*a, foot-.5), (*b, cap), (*a, cap))
    return {
        "schema": "world-three-context/v1",
        "positions_enu": [x for row in mesh.positions for x in row],
        "groups": [{"id": name, "support": False, "indices": idx,
                    "color": scene.materials[name]["base_color"],
                    "roughness": scene.materials[name]["roughness"]}
                   for name, idx in sorted(mesh.groups.items())],
    }

"""A public walking start on the library forecourt, not a review camera."""
import numpy as np
import shapely as sh
from shapely.geometry import LineString, shape

from src.map.authored import load_layers, origin_of, project_local

WEST_PATH = "仙林/way/0497"
WEST_ENTRY = "仙林/图书馆/西入口台阶"


def west_start(ground, start):
    """Face the installed first rise from the west pedestrian path.

    The old path 0490 crosses the flight itself. Read the installed edge, not
    the enclosing building bounds; leave the authored mesh and P4 untouched.
    'start' is the packer's usual dry-support and eye-height check.
    """
    paint = ground.get("riser_paint", {})
    if paint.get("entry_id") != WEST_ENTRY or not paint.get("rows"):
        raise ValueError("missing installed library west flight")
    xyz = np.asarray(ground["positions_enu"]).reshape(-1, 3)
    left, right = xyz[paint["rows"][0][:2], :2]
    if abs(left[0] - right[0]) > 1e-6 or left[1] <= right[1]:
        raise ValueError("library flight no longer faces west")
    toe = (left + right) / 2
    layers = load_layers(names=("campuses", "ways"))
    way, = (f for f in layers["ways"] if f["properties"]["id"] == WEST_PATH
            and f["properties"]["kind"] == "pedestrian")
    path = project_local(shape(way["geometry"]), origin_of(layers))
    axis = LineString([(path.bounds[0], toe[1]), toe])
    eye = path.intersection(axis)
    if eye.is_empty or eye.geom_type != "Point" or eye.x >= toe[0]:
        raise ValueError("no west path on the library stair axis")

    # Do not spawn on grass or across a gap. Check the full capsule plus
    # contact offset against horizontal pavement, not the decorative faces.
    strip = LineString([eye.coords[0], toe]).buffer(.30, cap_style="flat")
    pavement = []
    for g in ground["groups"]:
        if g["id"] == "paving-grey" and g.get("support"):
            faces = np.asarray(g["indices"][:3*g["ground_triangles"]], dtype=int).reshape(-1, 3)
            triangles = sh.polygons(xyz[faces, :2])
            pavement.extend(triangles[sh.intersects(triangles, strip)])
    if strip.difference(sh.union_all(pavement)).area > 1e-7:
        raise ValueError("incomplete library forecourt support")
    return start(round(eye.x, 6), round(eye.y, 6), 1., 0.)

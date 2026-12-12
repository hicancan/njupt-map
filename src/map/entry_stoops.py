"""Entrance relief in the authored local tangent frame, independent of the world raster."""
from dataclasses import dataclass
import json
import math

from shapely.geometry import Polygon, shape
from twinview_compile.building import Built
from twinview_compile.public_halls import Elevation


@dataclass(frozen=True)
class Stoop:
    key: str
    owner: str
    frame: Elevation
    paving: Polygon
    steps: dict
    returns: dict

    def uv(self, x, z):
        f = self.frame
        dx, dz = x - f.x, z - f.y
        return dx*f.tx + dz*f.ty, dx*f.nx + dz*f.ny

    def xy(self, u, v):
        f = self.frame
        return f.x + f.tx*u + f.nx*v, f.y + f.ty*u + f.ny*v

    def drop_m(self, u, v):
        """Stair at the entry, then a long, shallow tie into the unchanged plaza.

        The foreground and the inside slab already meet at the same elevation.
        Do not raise the doorway or leave a full-height lip at either end.
        """
        s = self.steps
        run = s["run_m"]
        depth = s["blend_end_m"] - s["landing_m"] - s["count"]*run
        down = math.floor((v-s["landing_m"])/run)+1
        up = math.floor((s["blend_end_m"]-v)/(depth/s["count"]))+1
        side = math.floor((s["width_m"]/2-abs(u))/run)+1
        return max(0, min(s["count"], down, up, side))*s["rise_m"]

    def wings(self, floor):
        """Build the paired shoulders out from the wall; never span the open passage."""
        a, f, out = self.returns, self.frame, Built(self.owner)
        supports = []
        w, outer, front = a["opening_m"]/2, a["outer_m"], a["projection_m"]
        height = a["height_m"]

        def box(mat, x0, y0, z0, x1, y1, z1):
            f.add(out, a[mat], x0, y0, floor+z0, x1, y1, floor+z1)

        def strip(mat, x0, x1, d, z0, z1):
            # Front-only mortar strips keep the glass grid light at mobile scale.
            corners = [(*self.xy(x, d), floor+z) for x,z in
                       ((x1,z0),(x0,z0),(x0,z1),(x1,z1))]
            out.part(a[mat]).quad(*corners, (x1,z0), (x0,z0), (x0,z1), (x1,z1))

        for left, right in ((-outer, -w), (w, outer)):
            box("wall", left, -.24, 0, right, front, height)
            plan = Polygon([self.xy(x,d) for x,d in
                            ((left,-.24),(right,-.24),(right,front+.16),(left,front+.16))])
            supports.append((plan, floor, floor+height))
            # Deep returns at the narrow throat, stepped pale piers and a shadow course.
            for x in (left, right-.32):
                box("wall", x, front, 0, x+.32, front+.34, height)
            for z in (3.43, 3.74, height-.15):
                box("trim", left, front, z, right, front+.24, z+.15)
            box("reveal", left+.32, front, 3.58, right-.32, front+.025, 3.74)
            jamb = left if left > 0 else right-.22
            box("frame", jamb, front+.34, 0, jamb+.22, front+.39, 1.99)

        pitch = a["block_m"]
        for centre in a["stack_centres_m"]:
            x0, x1 = centre-a["columns"]*pitch/2, centre+a["columns"]*pitch/2
            for sill in a["sills_m"]:
                head = sill + a["rows"]*pitch
                box("glass", x0, front, sill, x1, front+.035, head)
                for x in (x0-.14, x1):
                    box("trim", x, front, sill, x+.14, front+.16, head)
                for z in (sill-.12, head):
                    box("wall", x0-.14, front, z, x1+.14, front+.18, z+.12)
                for j in range(1, a["columns"]):
                    x = x0 + j*pitch
                    strip("mortar", x-.012, x+.012, front+.045, sill, head)
                for j in range(1, a["rows"]):
                    z = sill + j*pitch
                    strip("mortar", x0, x1, front+.05, z-.013, z+.013)
                    strip("reveal", x0, x1, front+.04, z-.041, z-.013)
        return out.unique, tuple(supports)


def entry_stoops(root, layers, local):
    path = root / "twin/landscape/entry-stoops.json"
    if not path.is_file():
        return
    data = json.loads(path.read_bytes())
    if data["format"] != "map-entry-stoops/1":
        raise ValueError("unknown entry stoop format")

    def one(layer, key):
        match, = [r for r in layers[layer] if r["properties"]["id"] == key]
        return match["properties"], local(shape(match["geometry"]))

    seen = set()
    for row in data["rows"]:
        key = row["entrance"]
        props, door = one("entrances", key)
        _, paving = one("surfaces", row["surface"])
        s, a = row["steps"], row["returns"]
        if (key in seen or not 1 <= s["count"] <= 6 or s["rise_m"] != .125
                or s["run_m"] < .4 or s["landing_m"] <= a["projection_m"]+.5
                or s["blend_end_m"] <= s["landing_m"] + s["count"]*(s["run_m"]+1)
                or s["width_m"] < a["opening_m"] + 2*s["count"]*s["run_m"] or a["opening_m"] < 3):
            raise ValueError(f"{key}: unsafe or duplicate entry stoop")
        seen.add(key)
        f = Elevation((door.x, door.y), row["bearing"])
        stair = Stoop(key, props["parent"], f, paving, s, a)
        footprint = Polygon([stair.xy(u*s["width_m"]/2, v) for u,v in
                             [(-1,s["landing_m"]), (1,s["landing_m"]),
                              (1,s["blend_end_m"]), (-1,s["blend_end_m"])]])
        if not paving.covers(footprint):
            raise ValueError(f"{key}: entry steps leave their mapped forecourt")
        yield stair

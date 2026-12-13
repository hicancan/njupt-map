"""Street elevations for the east wings and higher links of Teaching 3 and 4.

A refinement of the visual skeleton, not a replacement for navigation geometry.
The two siblings share the original four-metre module, not the pier grouping.
"""
from __future__ import annotations

import hashlib
import json
from math import dist, isclose

from shapely.geometry import LineString
from shapely import union_all

from compile import CODE_ROOT, ROOT
from src.map.authored import load_layers
from src.map.storey_levels import storey_layout


STREET = json.loads((CODE_ROOT / "world-three/authors/teaching_street.json").read_bytes())


class Elevation:
    """Place each landing and canopy from map entities, never camera coordinates."""

    def __init__(self, scene, props, forms):
        owner = props["id"]
        self.rule = rule = STREET["buildings"][owner]
        self.art = json.loads((ROOT / f"twin/buildings/{owner.split('/')[-1]}.json").read_bytes())
        self.outer, = (f for f in self.art["facades"]
                       if f["where"]["ring"] == "outer" and "facing" not in f["where"])
        self.wings = union_all([scene.polygon(f) for f in forms if f["properties"]["base"] == 0
                               and f["properties"]["id"].rsplit("/", 1)[-1] != rule["link_form"]])
        self.floors = storey_layout(props["levels"], props["height_m"], authored=props["storey_heights_m"])
        self.canopy, = (f for f in self.art["features"] if f["c"] == "entrance-canopy")
        door = scene.lookup("entrances", self.canopy["entrance"])
        if door["properties"]["parent"] != owner or self.art["id"] != owner:
            raise ValueError("teaching entrance owner mismatch")
        self.entrance = scene.polygon(door)
        if hashlib.sha256((ROOT/"map/layers/cores.geojson").read_bytes()).hexdigest() != STREET["cores_sha256"]:
            raise ValueError("review the changed teaching stair footprints")
        stairs = {v["properties"]["id"]: v for v in load_layers(ROOT, names=["cores"])["cores"]
                  if v["properties"]["kind"] == "stairs"}
        core_ids = [f"{owner}/{i}/{rule['stair']}" for i in range(1, len(self.floors))]
        points = [scene.polygon(stairs[k]).centroid for k in core_ids]
        if any(p.distance(points[0]) > .5 for p in points):
            raise ValueError("teaching stair stack is no longer vertically aligned")
        self.core = points[0]
        self.audit = dict(evidence=rule["evidence"], core_ids=core_ids, entrance=self.canopy["entrance"],
                          canopy_count=0, stair_count=0, windows=0, runs=0, bay_group=rule["bay_group"])

    def receipt(self):
        if (self.audit["canopy_count"], self.audit["stair_count"]) != (1, 1):
            raise ValueError("expected one anchored canopy and stair stack per teaching frontage")
        return self.audit

    def draw(self, mesh, a, b, form_id, seat, top, east):
        rule = self.rule
        key = form_id.rsplit("/", 1)[-1]
        width = dist(a, b)
        if key not in (rule["street_form"], rule["link_form"]) or width < 10:
            return False
        link = key == rule["link_form"]
        dx, dy = (b[0] - a[0])/width, (b[1] - a[1])/width
        # Outer rings are CCW. Only dress the long east face, the exposed
        # ends of that wing and the two long fronts of the taller link.
        east_face = dy > .98 and max(a[0], b[0]) > east - 3
        if link:
            if abs(dx) < .98:
                return False
        elif not east_face and not (abs(dx) > .98 and min(a[0], b[0]) > east - 60):
            return False
        storeys = self.floors if link else self.floors[:-1]
        if not isclose(sum(storeys[-1]), top, abs_tol=.001):
            raise ValueError("unexpected teaching form height")
        self.audit["runs"] += 1
        edge = LineString([a, b])
        # Reserve the full canopy span on the ground floor and align the
        # vertical accent only to an east-facing edge beside the real core.
        core = edge.project(self.core) if east_face and edge.distance(self.core) < 5 else None
        entry = edge.project(self.entrance) if edge.distance(self.entrance) < 1.5 else None
        # The lower bodies can bury the link up to the fifth floor.
        # Keep windows only on its exposed storeys, not inside the wing.
        buried = link and self.wings.intersection(edge).length > width / 2
        face = _Front(mesh, a, b, seat)
        glass = rule["link_glass"] if link else "glass-blue"
        module = self.outer["bay_m"]
        margin = self.outer["margin_m"]
        count = max(1, round((width-2*margin) / module))
        pitch = (width-2*margin) / count
        if core is not None:
            self.audit["stair_count"] += 1
        if entry is not None:
            self.audit["canopy_count"] += 1

        for level, (z, height) in enumerate(storeys, 1):
            if buried and level < len(storeys):
                face.wall(self.art["wall"], 0, width, z, z+height)
                continue
            pattern = "1" if level == 1 else "2-4" if level <= 4 else "5-"
            spec, = self.outer["floors"][pattern]["A"]
            head = z+height
            lip = self.art["bands"][int(level == len(storeys))]
            lintel = head-lip["h_m"]
            face.wall(lip["material"], 0, width, lintel, head)
            blocks = []
            if entry is not None and level == 1:
                half = self.canopy["w_m"]/2
                blocks.append((entry-half, entry+half, "entry"))
            if core is not None:
                half = rule["stair_span_m"]/2
                blocks.append((core-half, core+half, "stairs"))

            # Pair adjacent bays on the northern building using a slim
            # centre post and wider outer piers, never an arbitrary re-scale.
            for i in range(count):
                centre = margin+pitch*(i+.5)
                span = min(spec["w_m"], pitch-self.outer["piers"]["w_m"])
                left, right = centre-span/2, centre+span/2
                if rule["bay_group"] == 2 and (i % 2 or i+1 < count):
                    shift = (pitch-span-.22)/2
                    shift *= -1 if i % 2 else 1
                    left, right = left+shift, right+shift
                if any(left < r+.14 and right > l-.14 for l, r, role in blocks if role != "bay"):
                    continue
                blocks.append((left, right, "bay"))
            cursor = 0
            for left, right, role in sorted(blocks):
                if not cursor < left < right < width:
                    raise ValueError("opening or stair stack escapes the mapped facade")
                face.wall(rule["pier"], cursor, left, z, lintel)
                if role == "stairs":
                    sill, cap = z+.16, lintel-.08
                    material = rule["stair_glass"]
                elif role == "entry":
                    face.canopy(left, right, self.canopy)
                    sill, cap = z+.04, self.canopy["h_m"]-.4
                    material = "glass-dark"
                else:
                    self.audit["windows"] += 1
                    sill = z+spec["sill_m"]
                    cap = sill+spec["h_m"]
                    material = glass
                if not z < sill < cap < lintel:
                    raise ValueError("teaching window exceeds its storey")
                face.wall(self.art["wall"], left, right, z, sill)
                face.wall(self.art["wall"], left, right, cap, lintel)
                face.pocket(left, right, sill, cap, rule["reveal_m"] * (2 if link else 1),
                            material, split=role != "bay")
                cursor = right
            face.wall(rule["pier"], cursor, width, z, lintel)
        return True


class _Front:
    """Outward-wound quads in distance along wall, height and inward reveal."""
    def __init__(self, mesh, a, b, seat):
        self.mesh, self.a, self.seat = mesh, a, seat
        self.dx = (b[0]-a[0])/dist(a, b)
        self.dy = (b[1]-a[1])/dist(a, b)

    def quad(self, mat, *coords):
        p, q, r, s = [(round(self.a[0]+x*self.dx-d*self.dy, 3),
                       round(self.a[1]+x*self.dy+d*self.dx, 3),
                       round(self.seat+z, 3)) for x, z, d in coords]
        self.mesh.face(mat, p, q, r)
        self.mesh.face(mat, p, r, s)

    def wall(self, mat, l, r, lo, hi, d=0):
        self.quad(mat, (l, lo, d), (r, lo, d), (r, hi, d), (l, hi, d))

    def jambs(self, l, r, lo, hi, d, mat):
        self.quad(mat, (l, lo, 0), (l, lo, d), (l, hi, d), (l, hi, 0))
        self.quad(mat, (r, lo, d), (r, lo, 0), (r, hi, 0), (r, hi, d))
        self.quad(mat, (l, lo, 0), (r, lo, 0), (r, lo, d), (l, lo, d))
        self.quad(mat, (l, hi, d), (r, hi, d), (r, hi, 0), (l, hi, 0))

    def pocket(self, l, r, lo, hi, d, mat, *, split):
        self.jambs(l, r, lo, hi, d, "tile-white")
        if not split:
            self.wall(mat, l, r, lo, hi, d)
            return
        middle = (l+r)/2
        self.wall(mat, l, middle-.07, lo, hi, d)
        self.wall("alu-grey", middle-.07, middle+.07, lo, hi, d)
        self.wall(mat, middle+.07, r, lo, hi, d)

    def canopy(self, l, r, spec):
        # Cantilever only; adding free-standing supports needs a collider.
        z, d = spec["h_m"], -spec["d_m"]
        self.jambs(l, r, z-.24, z, d, "tile-white")
        self.wall("stone-dark-grey", l, r, z-.24, z, d)

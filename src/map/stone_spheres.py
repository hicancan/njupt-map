"""Shared authored placements and meshes for stone ball bollards."""
from dataclasses import dataclass
import json
from math import cos, hypot, isfinite, pi, sin

from shapely.geometry import LineString, Point, shape
from twinview_compile.mesh import Part, cylinder


@dataclass(frozen=True)
class Sphere:
    key: str
    x: float
    z: float
    diameter: float
    material: str

    @property
    def radius(self):
        return self.diameter / 2

    @property
    def height(self):
        return self.diameter * 1.12

    @property
    def half_collision(self):
        # Inscribed axis-aligned hull; never wider than the visual sphere diameter.
        return self.radius * .70

    def mesh(self):
        part = Part(self.material)
        sides = 12
        r = self.radius
        cylinder(part, self.x, self.z, r*.91, 0, .075, sides=sides)
        z0 = self.height-r
        rings = []
        # The bottom tip is obscured by the round base.
        for j in range(-3, 4):
            a = j*pi/8
            rings.append([(self.x+r*cos(a)*cos(i*2*pi/sides),
                           self.z+r*cos(a)*sin(i*2*pi/sides), z0+r*sin(a))
                          for i in range(sides)])
        uv = (0., 0.)
        for low, high in zip(rings, rings[1:]):
            for i in range(sides):
                k = (i+1)%sides
                part.quad(low[i], low[k], high[k], high[i], uv, uv, uv, uv)
        for i in range(sides):
            part.tri(rings[-1][i], rings[-1][(i+1)%sides],
                     (self.x, self.z, self.height), uv, uv, uv)
        return part


def sphere_placements(root, layers, local, materials):
    source = root / "twin/landscape/stone-spheres.json"
    if not source.is_file():
        return
    table = json.loads(source.read_bytes())
    if table["format"] != "map-stone-spheres/1":
        raise ValueError("unknown stone sphere format")

    def project(layer, key):
        hits = [local(shape(f["geometry"])) for f in layers[layer]
                if f["properties"]["id"] == key]
        if len(hits) != 1:
            raise ValueError(f"stone sphere reference must be unique: {key}")
        return hits[0]

    seen = set()
    for row in table["rows"]:
        key, mat, diameter = (row[k] for k in ("id", "material", "diameter_m"))
        setback = row["setback_m"]
        if key in seen or mat not in materials or not .25 <= diameter <= .7 or not 1.5 <= setback <= 5:
            raise ValueError(f"invalid stone sphere row: {key}")
        seen.add(key)
        paving = project("surfaces", row["surface"])
        routes = [project("ways", w) for w in row["protected_ways"]]
        if not routes:
            raise ValueError(f"no protected routes: {key}")
        walk = LineString(row["walk_east_north_m"])
        clearance = row["pedestrian_clearance_m"]
        if not walk.is_valid or not .8 <= clearance <= 1.5:
            raise ValueError(f"invalid stone sphere sidewalk clearance: {key}")
        stations = row["stations_east_north_m"]
        for i, (x, z) in enumerate(stations, 1):
            if not (isfinite(x) and isfinite(z)):
                raise ValueError(f"nonfinite stone sphere station: {key}")
            p = Point(x, z)
            if not paving.covers(p) or min(p.distance(w) for w in routes) < setback:
                raise ValueError(f"stone sphere outside paving or inside a route: {key}/{i}")
            if walk.distance(p) < clearance:
                raise ValueError(f"stone sphere intersects the protected sidewalk: {key}/{i}")
            if any(hypot(x-a, z-b) < diameter+.9 for a, b in stations[:i-1]):
                raise ValueError(f"stone spheres leave insufficient clear separation: {key}/{i}")
            yield Sphere(f"{key}/{i:02}", x, z, diameter, mat)

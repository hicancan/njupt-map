"""Compile observed, font-independent sign outlines into closed architectural lettering."""
from dataclasses import dataclass
import json
import math

from shapely.affinity import scale, translate
from shapely.geometry import MultiPolygon, Polygon

from .mesh import Part, extrude


@dataclass(frozen=True)
class Sign:
    material: str
    height_m: float
    depth_m: float
    ink: MultiPolygon

    @property
    def width_m(self):
        left, _, right, _ = self.ink.bounds
        return (right-left)*self.height_m


def _ring(ring):
    if (not isinstance(ring, list) or len(ring) < 3 or
            any(not isinstance(p, list) or len(p) != 2 or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in p) or
                not (-50 <= p[0] <= 50 and 0 <= p[1] <= 1) for p in ring)):
        raise ValueError('invalid normalized ring')
    if len({tuple(p) for p in ring}) != len(ring):
        raise ValueError('rings must omit their closing point and cannot repeat a point')
    return ring


def load(folder, materials):
    """Read vector data only; provenance and observation images never enter the build."""
    signs = {}
    for path in sorted(folder.glob('*.json')):
        try:
            data = json.loads(path.read_bytes())
            height, depth = data['height_m'], data['depth_m']
            if (any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in (height, depth))
                    or depth > height or data['material'] not in materials):
                raise ValueError('invalid dimensions or unknown material')
            glyphs = data['glyphs']
            if (not glyphs or not isinstance(data['text'], str) or
                    any(not isinstance(g['character'], str) or len(g['character']) != 1 or not g['polygons'] for g in glyphs)
                    or ''.join(g['character'] for g in glyphs) != data['text']):
                raise ValueError('glyphs must match the visible text in reading order')
            polygons = [Polygon(_ring(p['outer']), [_ring(h) for h in p['holes']])
                        for g in glyphs for p in g['polygons']]
            ink = MultiPolygon(polygons)
            if not ink.is_valid or ink.is_empty or ink.area <= 0 or any(p.area <= 0 for p in polygons):
                raise ValueError('outlines cross, touch along edges, or have invalid counters')
            _, bottom, _, top = ink.bounds
            if not (math.isclose(bottom, 0, abs_tol=1.e-5) and math.isclose(top, 1, abs_tol=1.e-5)):
                raise ValueError('sign must span normalized heights 0..1')
            signs[path.stem] = Sign(data['material'], height, depth, ink)
        except (KeyError, TypeError, ValueError) as err:
            raise ValueError(f'{path.name}: {err}') from err
    return signs


def get(signs, name):
    try:
        return signs[name]
    except KeyError as err:
        raise ValueError(f'unknown authored sign {name!r}') from err


def write(part, sign, origin, right, bottom):
    """Stand actual solids on the given baseline, facing the viewer to the right of `right`."""
    left, _, edge, _ = sign.ink.bounds
    profile = translate(scale(sign.ink, sign.height_m, sign.height_m, origin=(0, 0)),
                        -(left+edge)*.5*sign.height_m)
    solid = Part(part.material)
    extrude(solid, profile, sign.depth_m/2)
    x, y = origin
    dx, dy = right  # (-dy, dx) points inward; the front face is at negative local y.
    part.positions.extend((x+dx*u-dy*v, y+dy*u+dx*v, bottom+z) for u, v, z in solid.positions)
    part.uvs.extend(solid.uvs)
    part.ao.extend(solid.ao)

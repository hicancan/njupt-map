"""Generators for the vocabulary's components.

Each generator takes the merged parameters (component defaults, then the grammar's values) and returns parts keyed by
material slot. Local frame: metres, origin at the middle of the component's bottom edge, +x along the wall, +y out of
the wall, +z up. A component that belongs on a wall starts at y = 0, the wall's face.
"""
from __future__ import annotations
import math

from .gateways import pavilion as campus_pavilion
from .mesh import Part, box, cylinder
from .residence import balcony as residence_balcony
from .residence_detail import solar_bank
from .site_furniture import campus_letter_sign, parked_cycle
from .teaching_components import (classroom_doorlight, gallery, roof_pyramids, roof_riser,
                                  roof_service_frame, roof_unit_row, vent_grid)


def window(p):
    w, h, f, reveal = p['w_m'], p['h_m'], p['frame_m'], p['reveal_m']
    cols, rows = p.get('mullions', [1, 1])
    frame, glass = Part('frame'), Part('glass')
    # surround: the reveal reads as depth because the frame stands proud of the glass
    box(frame, -w / 2 - f, 0, 0, w / 2 + f, reveal, f)
    box(frame, -w / 2 - f, 0, h - f, w / 2 + f, reveal, h)
    box(frame, -w / 2 - f, 0, f, -w / 2, reveal, h - f)
    box(frame, w / 2, 0, f, w / 2 + f, reveal, h - f)
    for i in range(1, cols):
        x = -w / 2 + w * i / cols
        box(frame, x - f / 3, 0, f, x + f / 3, reveal * .6, h - f)
    for j in range(1, rows):
        z = h * j / rows
        box(frame, -w / 2, 0, z - f / 3, w / 2, reveal * .6, z + f / 3)
    glass.quad((w / 2, .01, f), (-w / 2, .01, f), (-w / 2, .01, h - f), (w / 2, .01, h - f),
               (w / 2, f), (-w / 2, f), (-w / 2, h - f), (w / 2, h - f), (.7, .7, .9, .9))
    return {'frame': frame, 'glass': glass}


def curtain_wall(p):
    w, h, f = p['w_m'], p['h_m'], p['frame_m']
    gx, gz = p['grid_m']
    frame, glass = Part('frame'), Part('glass')
    glass.quad((w / 2, .02, 0), (-w / 2, .02, 0), (-w / 2, .02, h), (w / 2, .02, h), (w / 2, 0), (-w / 2, 0), (-w / 2, h), (w / 2, h))
    for i in range(int(round(w / gx)) + 1):
        x = -w / 2 + min(w, i * gx)
        box(frame, x - f / 2, 0, 0, x + f / 2, .12, h)
    for j in range(int(round(h / gz)) + 1):
        z = min(h, j * gz)
        box(frame, -w / 2, 0, z - f / 2, w / 2, .1, z + f / 2)
    return {'frame': frame, 'glass': glass}


def pier(p):
    body = Part('body')
    box(body, -p['w_m'] / 2, 0, 0, p['w_m'] / 2, p['depth_m'], p['h_m'])
    return {'body': body}


def band(p):
    body = Part('body')
    box(body, -p['w_m'] / 2, 0, 0, p['w_m'] / 2, p['depth_m'], p['h_m'], bottom=True)
    return {'body': body}


def canopy(p):
    w, d, h, slab = p['w_m'], p['d_m'], p['h_m'], p['slab_m']
    s, c = Part('slab'), Part('column')
    box(s, -w / 2, 0, h - slab, w / 2, d, h, bottom=True)
    n = int(p.get('columns', 2))
    for i in range(n):
        x = -w / 2 + .3 + (w - .6) * (i / (n - 1) if n > 1 else .5)
        cylinder(c, x, d - .3, .18, 0, h - slab, sides=10, cap=False)
    return {'slab': s, 'column': c}


def skylight(p):
    w, d, h = p['w_m'], p['d_m'], p['h_m']
    frame, glass = Part('frame'), Part('glass')
    box(frame, -w / 2, -d / 2, 0, w / 2, d / 2, .25)
    glass.quad((-w / 2 + .1, -d / 2 + .1, .25), (w / 2 - .1, -d / 2 + .1, .25), (w / 2 - .1, 0, h), (-w / 2 + .1, 0, h),
               (-w / 2, 0), (w / 2, 0), (w / 2, d / 2), (-w / 2, d / 2))
    glass.quad((w / 2 - .1, d / 2 - .1, .25), (-w / 2 + .1, d / 2 - .1, .25), (-w / 2 + .1, 0, h), (w / 2 - .1, 0, h),
               (w / 2, 0), (-w / 2, 0), (-w / 2, d / 2), (w / 2, d / 2))
    return {'frame': frame, 'glass': glass}


def box_generator(p):
    body = Part('body')
    box(body, -p['w_m'] / 2, -p['d_m'] / 2, 0, p['w_m'] / 2, p['d_m'] / 2, p['h_m'])
    return {'body': body}


def ac_unit(p):
    body = Part('body')
    box(body, -p['w_m'] / 2, -p['d_m'] / 2, 0, p['w_m'] / 2, p['d_m'] / 2, p['h_m'])
    return {'body': body}


def railing(p):
    body = Part('body')
    w, h = p['w_m'], p['h_m']
    box(body, -w / 2, 0, h - .05, w / 2, .05, h)
    n = max(1, int(round(w / p['post_m'])))
    for i in range(n + 1):
        x = -w / 2 + w * i / n
        box(body, x - .025, 0, 0, x + .025, .05, h - .05)
    return {'body': body}


def column(p):
    body = Part('body')
    cylinder(body, 0, 0, p['r_m'], 0, p['h_m'], sides=16)
    return {'body': body}


def tree(p):
    """A trunk and a crown of a few lumpy masses; the species decides the silhouette."""
    height, crown_w, form = p['height_m'], p['crown_m'], p.get('form', 'round')
    trunk, crown = Part('trunk'), Part('crown')
    trunk_h = height * (.35 if form != 'conical' else .25)
    cylinder(trunk, 0, 0, max(.12, height * .02), 0, trunk_h + .5, sides=7, cap=False)
    seed = int(p.get('seed', 0))
    def blob(cx, cy, cz, rx, rz, sides=9, stacks=5):
        for i in range(stacks):
            t0, t1 = math.pi * i / stacks - math.pi / 2, math.pi * (i + 1) / stacks - math.pi / 2
            for j in range(sides):
                a0, a1 = 2 * math.pi * j / sides, 2 * math.pi * (j + 1) / sides
                def at(t, a):
                    wob = 1 + .12 * math.sin(3 * a + seed) * math.cos(2 * t + seed * .7)
                    return (cx + rx * wob * math.cos(t) * math.cos(a), cy + rx * wob * math.cos(t) * math.sin(a), cz + rz * math.sin(t))
                q = [at(t0, a0), at(t0, a1), at(t1, a1), at(t1, a0)]
                shade = [.55 + .45 * (math.sin(t) * .5 + .5) for t in (t0, t0, t1, t1)]
                crown.quad(*q, *[(v[0], v[2]) for v in q], shade)
    r = crown_w / 2
    if form == 'conical':
        for k, s in enumerate((1., .75, .45)):
            blob(0, 0, trunk_h + (height - trunk_h) * (.25 + .28 * k), r * s, (height - trunk_h) * .28)
    elif form == 'weeping':
        blob(0, 0, trunk_h + (height - trunk_h) * .55, r, (height - trunk_h) * .55)
    else:
        blob(0, 0, trunk_h + (height - trunk_h) * .5, r, (height - trunk_h) * .5)
        blob(r * .35, -r * .2, trunk_h + (height - trunk_h) * .62, r * .6, (height - trunk_h) * .35)
    return {'trunk': trunk, 'crown': crown}


from .sports_components import football_goal, basket_goal, court_net, court_fence, court_light, bleacher, stand_canopy

GENERATORS = {
    'football_goal': football_goal, 'basket_goal': basket_goal, 'court_net': court_net, 'court_fence': court_fence, 'court_light': court_light, 'bleacher': bleacher, 'stand_canopy': stand_canopy,
    "residence_balcony": residence_balcony,
    "solar_bank": solar_bank,
    "campus_pavilion": campus_pavilion,
    "campus_letter_sign": campus_letter_sign, "parked_cycle": parked_cycle,
    'roof_riser': roof_riser, 'roof_service_frame': roof_service_frame, 'roof_unit_row': roof_unit_row,
    'gallery': gallery, 'vent_grid': vent_grid, 'classroom_doorlight': classroom_doorlight, 'roof_pyramids': roof_pyramids,
    'window': window, 'curtain_wall': curtain_wall, 'pier': pier, 'band': band, 'canopy': canopy,
    'skylight': skylight, 'box': box_generator, 'ac_unit': ac_unit, 'railing': railing, 'column': column, 'tree': tree,
}

"""Translate map-anchored forecourt rules into small reusable props and surface lines."""
from __future__ import annotations

import math
import random

from shapely import constrained_delaunay_triangles, union_all
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, Point, Polygon, box as rect, shape
from shapely.geometry.polygon import orient
from shapely.ops import substring

from .forecourt import rail, selected
from .ground import STEP_M
from .mesh import Part, box, rings


def extrude(part, profile, half_depth):
    """Extrude a local X/Z outline about Y=0; holes stay open."""
    for poly in getattr(profile, 'geoms', (profile,)):
        if poly.geom_type != 'Polygon' or poly.is_empty:
            continue
        for tri in constrained_delaunay_triangles(poly).geoms:
            a, b, c = list(orient(tri).exterior.coords)[:3]
            for u, v, w, y in ((a, b, c, -half_depth), (a, c, b, half_depth)):
                part.tri((u[0], y, u[1]), (v[0], y, v[1]), (w[0], y, w[1]), u, v, w)
        for _, loop in rings(poly):
            for a, b in zip(loop, loop[1:]):
                part.quad((a[0], -half_depth, a[1]), (a[0], half_depth, a[1]),
                          (b[0], half_depth, b[1]), (b[0], -half_depth, b[1]), a, a, b, b)


def outline(points, holes=()):
    return Polygon(points, holes)


# Unit-height vinyl/metal silhouettes. Read left to right from the lawn
# (the -Y face); the P's counter is a true opening rather than an overlay.
LETTERS = {
    'I': (.43, outline([(0,0),(.43,0),(.43,.07),(.31,.09),(.28,.15),(.28,.85),(.31,.91),(.43,.93),
                        (.43,1),(0,1),(0,.93),(.12,.91),(.15,.85),(.15,.15),(.12,.09),(0,.07)])),
    '♥': (1., outline([(.50,0),(.32,.16),(.15,.33),(.05,.49),(0,.64),(.006,.78),(.065,.89),
                         (.15,.96),(.26,1),(.36,.981),(.44,.931),(.50,.856),(.56,.931),(.64,.981),
                         (.74,1),(.85,.96),(.935,.89),(.994,.78),(1,.64),(.95,.49),(.85,.33),(.68,.16)])),
    'N': (.9, outline([(0,0),(.22,0),(.22,.675),(.66,0),(.9,0),(.9,1),(.68,1),
                        (.68,.32),(.23,1),(0,1)])),
    'J': (.74, outline([(0,.34),(.205,.39),(.229,.27),(.28,.19),(.365,.165),(.442,.19),(.492,.25),
                         (.52,.36),(.52,1),(.74,1),(.74,.365),(.705,.218),(.638,.105),(.528,.027),
                         (.375,0),(.225,.024),(.12,.089),(.049,.186)])),
    'U': (.92, outline([(0,1),(.222,1),(.222,.374),(.25,.244),(.31,.179),(.46,.144),(.614,.179),
                         (.677,.244),(.698,.374),(.698,1),(.92,1),(.92,.362),(.882,.207),(.796,.089),
                         (.658,.023),(.46,0),(.262,.023),(.124,.089),(.038,.207),(0,.362)])),
    'P': (.85, outline([(0,0),(.218,0),(.218,.36),(.49,.36),(.642,.386),(.755,.454),(.824,.554),
                         (.85,.68),(.824,.81),(.75,.912),(.64,.977),(.495,1),(0,1)],
                        [[(.218,.53),(.218,.825),(.475,.825),(.566,.802),(.62,.749),(.638,.675),
                          (.618,.608),(.565,.557),(.475,.53)]])),
    'T': (.94, outline([(0,.807),(.36,.807),(.36,0),(.582,0),(.582,.807),(.94,.807),(.94,1),(0,1)])),
}


def campus_letter_sign(p):
    h, gap, base = p['height_m'], p['gap_m'], p['base_m']
    letters, red = Part('letters'), Part('accent')
    sequence = p['text']
    span = sum(LETTERS[c][0] * h for c in sequence) + gap * (len(sequence)-1)
    x = -span / 2
    for c in sequence:
        w, profile = LETTERS[c]
        if c == '♥':
            profile = profile.buffer(-.013).buffer(.013,quad_segs=3)
        profile = translate(scale(profile, xfact=h, yfact=h, origin=(0, 0)), x, base)
        extrude(red if c == '♥' else letters, profile, p['extrusion_m']/2)
        x += w*h + gap
    box(red, -span/2-.12, -p['plinth_depth_m']/2, 0, span/2+.12, p['plinth_depth_m']/2, base)
    return {'letters': letters, 'accent': red}


def parked_cycle(_):
    """Quiet low-detail geometry, in metres and suitable for many instances."""
    rubber, frame, metal = Part('rubber'), Part('frame'), Part('metal')
    for x in (-.58, .58):
        wheel = Point(x,.31)
        extrude(rubber, wheel.buffer(.31,quad_segs=4).difference(wheel.buffer(.264,quad_segs=4)), .035)
        spokes = union_all([LineString(pts).buffer(.009,cap_style=2) for pts in (
            ((x-.267,.31),(x+.267,.31)),
            ((x,.043),(x,.577)),
        )])
        extrude(metal, spokes, .009)
    for a,b in (((-.58,.31),(-.29,.76)),((-.58,.31),(-.03,.35)),
                ((-.29,.76),(-.03,.35)),((-.29,.76),(.37,.74)),
                ((-.03,.35),(.37,.74))):
        extrude(frame, LineString([a,b]).buffer(.025,cap_style=2), .023)
    for a,b in (((.58,.31),(.37,.74)),((.37,.74),(.43,1.01)),((-.29,.76),(-.35,.89))):
        extrude(metal, LineString([a,b]).buffer(.017,cap_style=2), .017)
    box(metal,.398,-.235,.989,.457,.235,1.023)
    box(rubber,.395,-.257,.986,.462,-.146,1.032)
    box(rubber,.395,.146,.986,.462,.257,1.032)
    box(rubber,-.467,-.07,.887,-.246,.07,.936)
    box(rubber,-.079,-.117,.332,.019,.117,.367)
    return {'rubber': rubber, 'frame': frame, 'metal': metal}


def objects_near(layers, local, keys, extent):
    for k in keys:
        for f in layers[k]:
            g = local(shape(f['geometry']))
            if g.intersects(extent):
                yield f['properties'], g


def cycles(profile, entry, layers, local, ground_rules, plaza):
    """Generate strips along both mapped plaza rims, with real crossing gaps."""
    from .building import Placement
    objects = []
    stripe = []
    access, = selected(layers['entrances'], [profile['entrance']], local)
    hard = []
    for props, g in objects_near(layers, local, ('ways',), plaza.envelope.buffer(3)):
        rule = ground_rules['ways'].get(props['kind'])
        if props['kind'] in ('crossing','entrance'):
            hard.append(g.buffer(1.35))
        elif rule and rule['material'] == 'asphalt':
            hard.append(g.buffer(rule['width_m']/2 + 1.5))
    # Keep a full approach to the main stair open, including when the crossway
    # is modelled only in front of the door and not on both plaza rims.
    hard.append(LineString([(access.x,access.y),(plaza.bounds[0]-6,access.y)]).buffer(profile['aisle_half_m']))
    allowed = plaza.difference(union_all(hard))
    for row in profile['rows']:
        path = LineString(rail(selected(layers['ways'],entry['rails'][row['edge']],local)))
        reach = path.project(access)
        start = max(0., reach+row['span_m'][0])
        end = min(path.length, reach+row['span_m'][1])
        if end <= start:
            raise ValueError('cycle row is outside its forecourt rail')
        gen = random.Random(row['seed'])
        middle = (start+end)/2
        a,b = path.interpolate(middle-1),path.interpolate(middle+1)
        dx,dy = b.x-a.x,b.y-a.y
        inside = path.interpolate(middle)
        n = math.hypot(dx,dy)
        side = 1 if plaza.covers(Point(inside.x-dy/n*1.2,inside.y+dx/n*1.2)) else -1
        baseline = substring(path,start,end).offset_curve(side*row['offset_m'])
        # One subtle linear demarcation, not an invented coloured parking deck.
        guide = substring(path,start,end).offset_curve(side*.26)
        stripe.append(guide.buffer(.055,cap_style=2).intersection(allowed))
        for i in range(int(baseline.length/row['pitch_m'])):
            t = (i+.5)*row['pitch_m'] + gen.uniform(-.12,.12)
            p = baseline.interpolate(t)
            a,b = baseline.interpolate(t-.65),baseline.interpolate(t+.65)
            yaw = math.atan2(b.y-a.y,b.x-a.x)+side*math.pi/2+gen.uniform(-.14,.14)
            foot = translate(rotate(rect(-.89,-.262,.89,.262),yaw,origin=(0,0),use_radians=True),p.x,p.y)
            if allowed.covers(foot) and gen.random() < row['occupancy']:
                kind = 'parked-cycle' if gen.random() < row['accent_fraction'] else 'parked-cycle-muted'
                objects.append(Placement(kind,{},p.x,p.y,.151,yaw))
    lines = union_all(stripe)
    return ([] if lines.is_empty else [('paint-grey',lines,.158)]),objects


def parking_layout(profile, layers, local, ground_rules):
    """Short marked bays off a mapped service road; keep access and greens clear."""
    centre, = selected(layers['places'],[profile['anchor']],local)
    drive, = selected(layers['ways'],[profile['along']],local)
    a,b = drive.coords[0],drive.coords[-1]
    theta = math.atan2(b[1]-a[1],b[0]-a[0])
    # Point the row east, independently of way vertex storage direction.
    theta = (theta+math.pi/2)%math.pi-math.pi/2
    def transform(poly):
        return translate(rotate(poly,theta,origin=(0,0),use_radians=True),centre.x,centre.y)

    v,depth,pitch = profile['offset_m'],profile['depth_m'],profile['pitch_m']
    groups = profile['runs']
    x0 = min(group['start_m'] for group in groups)
    x1 = max(group['start_m']+group['bays']*pitch for group in groups)
    extent = transform(rect(x0,v,x1,v+depth)).buffer(2)
    keep = []
    for props,g in objects_near(layers,local,('buildings','greens','waters','sports','ways'),extent):
        if 'kind' not in props or g.geom_type in ('Polygon','MultiPolygon'):
            keep.append(g)
        elif props['kind'] in ('entrance','crossing'):
            keep.append(g.buffer(.9,cap_style=2))
        elif rule := ground_rules['ways'].get(props['kind']):
            keep.append(g.buffer(rule['width_m']/2+.25,cap_style=2))
    keep = union_all(keep)
    pads, lines, slots = [], [], []
    for group in groups:
        for i in range(group['bays']):
            u = group['start_m']+i*pitch
            bay = transform(rect(u,v,u+pitch,v+depth))
            if bay.intersection(keep).area > 1.e-6:
                continue
            pads.append(bay)
            slots.append((bay.centroid, theta+math.pi/2, bay))
            for x in (u,u+pitch):
                lines.append(transform(rect(x-.052,v+.15,x+.052,v+depth-.055)))
            lines.append(transform(rect(u,v+depth-.12,u+pitch,v+depth-.022)))
    if not pads:
        raise ValueError('parking layout has no unconstrained bays')
    pavement = union_all(pads)
    return [('asphalt',pavement,.142),('tile-white',union_all(lines).intersection(pavement),.156)], slots


def bays(profile, layers, local, ground_rules):
    return parking_layout(profile, layers, local, ground_rules)[0]


def layout(layers, local, ground_rules, plaza_entries, plaza_parts, entries):
    from .building import Placement
    pieces, props = [], []
    plaza = union_all([g for mat,g,z in plaza_parts if mat == 'paving-grey'])
    courtyards = {e['id']:e for e in plaza_entries}
    for entry in sorted(entries,key=lambda e:e['id']):
        if profile := entry.get('letter_sign'):
            pt, = selected(layers['entrances'],[profile['entrance']],local)
            lawn, = selected(layers['greens'],[profile['lawn']],local)
            dx,dy = profile['offset_m']
            x,y = pt.x+dx,pt.y+dy
            yaw = math.radians(profile['yaw_deg'])
            p = profile['parameters']
            width = sum(LETTERS[c][0]*p['height_m'] for c in p['text'])+p['gap_m']*(len(p['text'])-1)+.24
            foot = translate(rotate(rect(-width/2,-p['plinth_depth_m']/2,width/2,p['plinth_depth_m']/2),
                                    yaw,origin=(0,0),use_radians=True),x,y)
            if not lawn.covers(foot) or plaza.intersects(foot):
                raise ValueError('letter sign is not on its named lawn')
            lawn_level = ground_rules['order'].index('greens')*STEP_M
            props.append(Placement('campus-letter-sign',p,x,y,lawn_level,yaw))
        if profile := entry.get('cycle_strips'):
            lines,cycles_ = cycles(profile,courtyards[entry['forecourt']],layers,local,ground_rules,plaza)
            pieces.extend(lines)
            props.extend(cycles_)
        if profile := entry.get('motor_bays'):
            pieces.extend(bays(profile,layers,local,ground_rules))
    return pieces,props

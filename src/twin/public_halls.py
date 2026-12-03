"""Map-constrained stepped halls and shallow facade/roof details. Angles use map north as zero."""
import math

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box as rectangle

from .mesh import Part, box, flat, walls


def polygons(geometry):
    return [p for p in getattr(geometry, 'geoms', [geometry]) if p.geom_type == 'Polygon' and p.area > 1e-5]


def sheltered_masses(masses, clearance):
    """Preserve the surveyed pass-through height in both eager and detailed representations."""
    return [(p, max(base, clearance), top) for p, base, top in masses if top > max(base, clearance)]


def stepped_hall(solids, spec):
    """Lower two wings of the major hall without extending its mapped outline or maximum height."""
    poly, base, top = largest = max(solids, key=lambda row: row[0].area)
    lo, hi = spec['middle_fraction']
    if not 0 < lo < hi < 1 or not 0 < spec['wing_height_fraction'] < 1:
        raise ValueError('stepped hall proportions must lie strictly between zero and one')
    yaw = spec['axis_from_east_deg']
    origin = poly.centroid.coords[0]
    along = affinity.rotate(poly, -yaw, origin=origin)
    x0, y0, x1, y1 = along.bounds; span = x1-x0
    central = affinity.rotate(rectangle(x0+lo*span, y0-2, x0+hi*span, y1+2), yaw, origin=origin)
    # A single uninterrupted lower hall; the central upper volume shares the same floor edge.
    deck = base + (top-base)*spec['wing_height_fraction']
    return [row for row in solids if row is not largest] + [(poly, base, deck)] + [
        (p, deck, top) for p in polygons(poly.intersection(central))]


class Elevation:
    """Local x along the front, y outward, z upward."""
    def __init__(self, xy, bearing):
        a = math.radians(bearing)
        self.x, self.y = xy
        self.nx, self.ny = math.sin(a), math.cos(a)
        self.tx, self.ty = self.ny, -self.nx

    def add(self, out, mat, x0, d0, z0, x1, d1, z1):
        if not (x1 > x0 and d1 > d0 and z1 > z0):
            raise ValueError('degenerate entrance element')
        tmp = Part(mat); box(tmp, x0, d0, z0, x1, d1, z1, bottom=True)
        dst = out.part(mat)
        dst.positions.extend((self.x+self.tx*u+self.nx*v, self.y+self.ty*u+self.ny*v, z)
                             for u, v, z in tmp.positions)
        dst.uvs.extend(tmp.uvs); dst.ao.extend(tmp.ao)


def frontage_position(poly, bearing, slide_m):
    """Place the front at the outermost intersection of a line through the mapped wing."""
    a = math.radians(bearing); nx, ny = math.sin(a), math.cos(a)
    c = poly.centroid
    x, y = c.x+ny*slide_m, c.y-nx*slide_m
    distance = math.hypot(poly.bounds[2]-poly.bounds[0], poly.bounds[3]-poly.bounds[1])+2
    line = LineString([(x-nx*distance, y-ny*distance), (x+nx*distance, y+ny*distance)])
    hits = line.intersection(poly.exterior)
    coords = [v for g in getattr(hits, 'geoms', [hits]) for v in g.coords]
    if not coords:
        raise ValueError('frontage axis misses mapped facade')
    return max(coords, key=lambda p: p[0]*nx+p[1]*ny)


def portal(out, spec, form):
    polygon, base, top = max(form, key=lambda row: row[0].area)
    f = Elevation(frontage_position(polygon, spec['bearing'], spec.get('slide_m', 0)), spec['bearing'])
    w, h = spec['width_m'], min(top-base, spec['height_m'])
    half = w/2; z = base+.15
    frame, glazing = spec['surround'], spec.get('glazing', 'glass-blue')
    depth = spec.get('front_depth_m', .8)
    f.add(out, glazing, -half, depth-.18, z, half, depth, z+h-.15)
    n = max(2, round(w/spec.get('mullion_pitch_m', 3.1)))
    for i in range(n+1):
        x = -half+i*w/n
        f.add(out, 'alu-grey', x-.065, depth, z, x+.065, depth+.12, z+h)
    for i in range(1, int(h//2.8)+1):
        at = z + i*h/(int(h//2.8)+1)
        f.add(out, 'alu-grey', -half, depth, at-.055, half, depth+.13, at+.055)
    for frac in spec.get('structural_grid', []):
        x = (frac-.5)*w
        f.add(out, 'concrete-light', x-.17, depth+.12, z, x+.17, depth+.44, z+h)
    for frac in spec.get('spandrels', []):
        at = z+frac*h
        f.add(out, 'paint-grey', -half, depth+.14, at-.14, half, depth+.34, at+.14)
    overhang = spec.get('top_overhang_m', 0.)
    if overhang:
        f.add(out, 'concrete-light', -half-.7, depth-.08, z+h-.10,
              half+.7, depth+overhang, z+h+.25)
    # Distinct raised lintel, solid side returns and a projecting lower entrance canopy.
    pw = min(w, spec.get('portal_width_m', w*.60)); ph = min(h-.1, spec.get('portal_height_m', h*.70))
    jamb = spec.get('jamb_m', .65)
    for x in (-pw/2, pw/2-jamb):
        f.add(out, frame, x, depth+.14, z, x+jamb, depth+1.3, z+ph)
    beam = spec.get('beam_m', jamb)
    f.add(out, frame, -pw/2, depth+.14, z+ph-beam, pw/2, depth+1.3, z+ph)
    if spec.get('centre_pier'):
        # A real central support divides the two entrance banks; door-leaf counts stay approximate.
        f.add(out, frame, -jamb/2, depth+.16, z, jamb/2, depth+1.30, z+ph-beam)
        for centre in (-pw*.23, pw*.23):
            for i in range(-2, 3):
                x = centre+i*1.0
                f.add(out, 'alu-grey', x-.06, depth+.06, z, x+.06, depth+.2, z+2.6)
            f.add(out, 'alu-grey', centre-2.05, depth+.06, z+2.53,
                  centre+2.05, depth+.2, z+2.62)
    canopy = spec.get('canopy_depth_m', 0)
    if canopy:
        f.add(out, frame, -pw/2+jamb, depth+.10, z+ph*.58,
              pw/2-jamb, depth+canopy, z+ph*.58+.28)


def podium_cladding(out, spec, form):
    """Separate low-wing facing, recessed window band and overhanging upper fascia on its mapped form."""
    footprint, base, top = max(form, key=lambda row: row[0].area)
    h = top-base
    for layer in spec['layers']:
        lower, upper = layer['height_fraction']
        if not 0 <= lower < upper <= 1: raise ValueError('podium cladding height outside mapped wing')
        parts = out.part(layer['material'])
        skin = footprint.simplify(.25, preserve_topology=True).buffer(layer['projection_m'], join_style=2)
        for f in polygons(skin):
            walls(parts, f, base+h*lower, base+h*upper, occlude_foot=False)
            # Show soffits where the fascia returns; do not fill across adjacent higher roofs.
            lip = f.difference(footprint)
            for edge in polygons(lip):
                flat(parts,edge,base+h*lower,up=False)
                flat(parts,edge,base+h*upper)


def roof_arc(out, spec, form):
    """A clipped raised crescent, not a circular auditorium invented outside the surveyed roof."""
    p, _, top = max(form, key=lambda row: row[0].area)
    c = p.centroid
    x, y = c.x+spec['offset_m'][0], c.y+spec['offset_m'][1]
    rx, ry = spec['radii_m']; angle = spec['axis_from_east_deg']
    def ellipse(a, b, shift=0):
        ring = affinity.scale(Point(0, shift).buffer(1, quad_segs=24), a, b, origin=(0,shift))
        return affinity.translate(affinity.rotate(ring, angle, origin=(0,0)), x, y)
    safe = p.buffer(-.6)
    if 'joined_spine' in spec:
        # The aerial view shows a red vertical parapet around a grey half-roof meeting a straight
        # service gallery. Preserve the visible deck and a thin rim, not a thick painted C on the roof.
        def orient(g):
            return affinity.translate(affinity.rotate(g,angle,origin=(0,0)), x, y)
        half = orient(rectangle(-rx*1.2,-ry*1.2,rx*1.2,.25))
        deck = ellipse(rx,ry).intersection(half).intersection(safe)
        rise = spec['rise_m']
        for geom in polygons(deck):
            # The flat back of the D disappears into the adjoining slatted service gallery.
            rim = geom.difference(geom.buffer(-.35))
            for q in polygons(rim):
                red = out.part(spec['material']);walls(red,q,top,top+rise,occlude_foot=False)
                flat(out.part('alu-grey'),q,top+rise)
            flat(out.part('alu-grey'),geom,top+rise-.36)
        spine = spec['joined_spine']; lw, ld = spine['length_m']/2, spine['depth_m']
        strips = [rectangle(-lw,0,lw,.28), rectangle(-lw,ld-.28,lw,ld)]
        n = round(2*lw/spine['pitch_m'])
        for i in range(n+1):
            at = min(2*lw-.20,i*2*lw/n)
            strips.append(rectangle(-lw+at,.28,-lw+at+.20,ld-.28))
        for strip in strips:
            for q in polygons(orient(strip).intersection(safe)):
                material = out.part('paint-grey')
                walls(material,q,top+.10,top+rise+.4,occlude_foot=False)
                flat(material,q,top+rise+.4)
        return
    plan = ellipse(rx, ry).difference(ellipse(rx*.88, ry*.94, ry*.27)).intersection(safe)
    for q in polygons(plan):
        part = out.part(spec['material']); walls(part, q, top, top+spec['rise_m'], occlude_foot=False)
        flat(part, q, top+spec['rise_m'])


def features(out, grammar, forms):
    for spec in grammar.get('public_hall_details', []):
        if spec['source_form'] not in forms:
            raise ValueError(f'{out.id}: unknown mapped hall form {spec["source_form"]}')
        form = forms[spec['source_form']]
        if spec['kind'] == 'portal': portal(out, spec, form)
        elif spec['kind'] == 'podium-cladding': podium_cladding(out, spec, form)
        elif spec['kind'] == 'roof-arc': roof_arc(out, spec, form)
        else: raise ValueError(f'{out.id}: unsupported hall detail {spec["kind"]}')

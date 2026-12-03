"""Map-constrained stepped halls and shallow facade/roof details. Angles use map north as zero."""
import math

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box as rectangle

from . import lettering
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


def portal(out, spec, form, signs=None):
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
    if label := spec.get('entrance_sign'):
        name = lettering.get(signs or {}, label['sign'])
        bottom = z+ph+label['rise_m']
        if name.width_m > pw or bottom+name.height_m > z+h:
            raise ValueError(f'{out.id}: entrance sign is outside the glazed portal')
        # Mount on the curtain wall above the central beam, not on the projecting lintel face.
        face = depth + .13 + name.depth_m/2
        lettering.write(out.part(name.material), name, (f.x+f.nx*face, f.y+f.ny*face),
                        (-f.tx,-f.ty), bottom)
    canopy = spec.get('canopy_depth_m', 0)
    if canopy:
        f.add(out, frame, -pw/2+jamb, depth+.10, z+ph*.58,
              pw/2-jamb, depth+canopy, z+ph*.58+.28)


def podium_cladding(out, spec, form):
    """Separate low-wing facing, recessed window band and overhanging upper fascia on its mapped form."""
    footprint, base, top = max(form, key=lambda row: row[0].area)
    h = top-base
    shell = footprint.simplify(.25, preserve_topology=True)
    if 'facing_tolerance_m' in spec:
        # Only regularise the low wing's shallow raster steps. Never span a court or genuine recess.
        shell = footprint.convex_hull
        if footprint.interiors or shell.hausdorff_distance(footprint) > spec['facing_tolerance_m']:
            raise ValueError('podium facing departs too far from its mapped form')
    for layer in spec['layers']:
        lower, upper = layer['height_fraction']
        if not 0 <= lower < upper <= 1: raise ValueError('podium cladding height outside mapped wing')
        parts = out.part(layer['material'])
        skin = shell.buffer(layer['projection_m'], join_style=2)
        for f in polygons(skin):
            walls(parts, f, base+h*lower, base+h*upper, occlude_foot=False)
            # Show soffits where the fascia returns; do not fill across adjacent higher roofs.
            lip = f.difference(footprint)
            for edge in polygons(lip):
                flat(parts,edge,base+h*lower,up=False)
                flat(parts,edge,base+h*upper)
            if 'course_m' in layer:
                n = max(1,round(h*(upper-lower)/layer['course_m']))
                seam = f.buffer(.018,join_style=2)
                for j in range(1,n):
                    z = base+h*(lower+(upper-lower)*j/n)
                    walls(out.part(layer['joint_material']),seam,z-.018,z+.018,occlude_foot=False)



def front_plane(footprint, spec):
    """A flat facing must clear every survey vertex across its width, not just the midpoint."""
    bearing, width = spec['bearing'], spec['width_m']
    f = Elevation(frontage_position(footprint, bearing, spec.get('slide_m', 0)), bearing)
    local = affinity.affine_transform(footprint, (f.tx, f.ty, f.nx, f.ny,
                                      -f.x*f.tx-f.y*f.ty, -f.x*f.nx-f.y*f.ny))
    half = width/2
    strip = local.intersection(rectangle(-half, local.bounds[1]-1, half, local.bounds[3]+1))
    if strip.is_empty or strip.bounds[0] > -half+.02 or strip.bounds[2] < half-.02:
        raise ValueError('front facing is wider than its supporting wing')
    front = strip.bounds[3]
    f.x += front*f.nx
    f.y += front*f.ny
    return f


def jointed_course(f, out, mat, x0, x1, low, high, face, pitch, seam):
    """Thin stone faces on continuous recessed backing; grooves do not enter the window bays."""
    n = max(1, round((x1-x0)/pitch))
    step = (x1-x0)/n
    f.add(out, 'granite-grey', x0, .05, low, x1, face-.05, high)
    for i in range(n):
        left, right = x0+i*step+seam/2, x0+(i+1)*step-seam/2
        f.add(out, mat, left, face-.06, low+seam/2, right, face, high-seam/2)


def stone_screen(out, spec, form):
    """Three reading distances: pale perimeter, proud vertical fins, separate cladding courses."""
    p, base, top = max(form, key=lambda row: row[0].area)
    f = front_plane(p, spec)
    w = spec['width_m']; low = base + spec['sill_m']
    head = top - spec['head_setback_m']
    jamb, fin, spandrel, crown = (spec[k] for k in ('jamb_m', 'fin_m', 'spandrel_m', 'crown_m'))
    cols, rows = spec['grid']
    pitch, seam = spec['panel_m'], spec['joint_m']
    if not (isinstance(cols, int) and cols > 1 and isinstance(rows, int) and rows >= 1
            and 0 < seam < min(fin, spandrel, pitch)/3 and low < head <= top):
        raise ValueError('invalid stone screen grid')
    left, right = -w/2, w/2
    cell = (w-2*jamb)/cols
    pitch_z = (head-low-crown)/rows
    if cell <= fin or pitch_z <= spandrel or jamb <= seam or crown <= seam:
        raise ValueError('stone screen proportions close its windows')
    face, mat = spec['projection_m'], spec['material']
    # A single wall of deeply recessed dark glass remains visible only in the window apertures.
    # The existing rear-wall bays do not generate hidden duplicates behind the replacement.
    out.placements[:] = [item for item in out.placements if not (
        item.component == 'window-casement' and low <= item.z+item.params['h_m'] and item.z < head
        and abs((item.x-f.x)*f.tx+(item.y-f.y)*f.ty) < w/2
        and -1.6 <= (item.x-f.x)*f.nx+(item.y-f.y)*f.ny <= .35
        and -math.sin(item.yaw)*f.nx+math.cos(item.yaw)*f.ny > .9)]
    f.add(out, 'glass-dark', left+.08, .075, low, right-.08, .12, head)
    for row in range(rows):
        z0 = low+row*pitch_z
        jointed_course(f,out,mat,left,right,z0,z0+spandrel,face,pitch,seam)
        z0 += spandrel; z1 = low+(row+1)*pitch_z
        for a,b in ((left,left+jamb),(right-jamb,right)):
            jointed_course(f,out,mat,a,b,z0,z1,face,pitch,seam)
        for j in range(1,cols):
            u = left+jamb+j*cell
            f.add(out, mat, u-fin/2, .09, z0, u+fin/2, face, z1)
    # Broad head is in two courses rather than a row of domestic white-finish tiles.
    for j in range(2):
        a = head-crown+j*crown/2
        jointed_course(f,out,mat,left,right,a,a+crown/2,face,pitch,seam)


def glazed_hood(out, spec, form):
    """Portal in the orange podium: deep opening, dark glazing, a single stone head at the top."""
    p, base, top = max(form, key=lambda row: row[0].area)
    f = front_plane(p, spec)
    half = spec['width_m']/2
    low, h = base+.10, spec['height_m']
    beam, jamb, splay, hood = (spec[k] for k in ('beam_m','jamb_m','splay_m','hood_m'))
    head = low+h-beam
    if not (0 < spec['transom_m'] < head-low < h and low+h <= top
            and 0 < jamb < jamb+splay < half and hood > .35 and spec['lights'] > 1):
        raise ValueError('invalid glazed hood')
    mat = spec['surround']
    f.add(out, spec['glazing'], -half+jamb-.06,.10,low,half-jamb+.06,.17,head+.04)
    # The dark frame and low transom are separate from the pale overhang; no canopy bisects the glass.
    transom = low+spec['transom_m']
    inner = half-jamb
    for i in range(spec['lights']+1):
        x = -inner+2*inner*i/spec['lights']
        f.add(out,'stone-dark-grey',x-.055,.17,low,x+.055,.29,head)
    f.add(out,'stone-dark-grey',-inner,.17,transom-.055,inner,.29,transom+.055)
    def point(x,y,z):
        return (f.x+f.tx*x+f.nx*y, f.y+f.ty*x+f.ny*y, z)
    face = out.part(mat)
    def panel_quad(points, uv):
        face.quad(*points,*uv)
    for sign in (-1,1):
        # Tapered side return: the inside edge leans towards the head, as in the front photograph.
        outer = sign*half
        def jamb_x(z):
            return sign*(inner-splay*(z-low)/(head-low))
        # Split the facing and the deep inside return at the same two joints.
        for j in range(3):
            a = low+j*(head-low)/3; b = low+(j+1)*(head-low)/3
            if j: a += .02
            if j < 2: b -= .02
            lo, hi = sorted((outer,jamb_x(a))); l1,r1 = sorted((outer,jamb_x(b)))
            edges = [(lo,a),(hi,a),(r1,b),(l1,b)]
            # CCW in (x,z) faces -y, so reverse the front winding.
            panel_quad([point(x,hood,z) for x,z in edges[::-1]], edges[::-1])
            panel_quad([point(x,.12,z) for x,z in edges],edges)
            for (u,z),(v,t) in zip(edges,edges[1:]+edges[:1]):
                panel_quad([point(u,hood,z),point(v,hood,t),point(v,.12,t),point(u,.12,z)],
                           [(0,0),(math.hypot(v-u,t-z),0),(math.hypot(v-u,t-z),hood),(0,hood)])
        # Dark joint backing stays behind the cut face, never across the glass.
        f.add(out,'granite-grey',min(outer,sign*(half-jamb+.08)),.13,low,
              max(outer,sign*(half-jamb+.08)),hood-.045,head)
    jointed_course(f,out,mat,-half,half,head,low+h,hood,spec['panel_m'],.045)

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
        theatre_roof(out, spec, safe, x, y, top)
        return
    plan = ellipse(rx, ry).difference(ellipse(rx*.88, ry*.94, ry*.27)).intersection(safe)
    for q in polygons(plan):
        part = out.part(spec['material']); walls(part, q, top, top+spec['rise_m'], occlude_foot=False)
        flat(part, q, top+spec['rise_m'])


def theatre_roof(out, spec, safe, x, y, top):
    """An open-ended curved wall and lower, D-shaped roof; no red wall on the diameter."""
    rx, ry = spec['radii_m']
    skin, rise, deck_h = spec['rim_m'], spec['rise_m'], spec['deck_rise_m']
    if not 0 < skin < min(rx,ry) or not 0 < deck_h < rise:
        raise ValueError('invalid theatre rim or deck')
    angle = math.radians(spec['axis_from_east_deg'])
    cs, sn = math.cos(angle), math.sin(angle)
    def xy(u,v):
        return (x+cs*u-sn*v, y+sn*u+cs*v)
    def arc(t, inset):
        return xy((rx-inset)*math.cos(t), (ry-inset)*math.sin(t))
    # Outer and inner arcs share stations. Only the tips have a red end face: the gallery occupies
    # the flat side. Resist silently slicing an entire new wall across the roof if the fit is wrong.
    n = 48
    ts = [math.pi+i*math.pi/n for i in range(n+1)]
    outer, inner = [arc(t,0) for t in ts], [arc(t,skin) for t in ts]
    footprint = Polygon(outer)
    if not safe.covers(footprint):
        raise ValueError('theatre roof exceeds its mapped support')
    deck = out.part(spec['deck_material'])
    flat(deck, Polygon(inner), top+deck_h)
    red = out.part(spec['material']); inside = out.part(spec['lining'])
    def side(part,a,b,z0,z1):
        w = math.dist(a,b)
        part.quad((*a,z0),(*b,z0),(*b,z1),(*a,z1),(0,z0),(w,z0),(w,z1),(0,z1))
    for a,b,c,d in zip(outer,outer[1:],inner[1:],inner):
        side(red,a,b,top,top+rise)
        side(inside,c,d,top+deck_h,top+rise)
        red.quad((*a,top+rise),(*b,top+rise),(*c,top+rise),(*d,top+rise),a,b,c,d)
    side(red,inner[0],outer[0],top,top+rise)
    side(red,outer[-1],inner[-1],top,top+rise)
    # Expose the thickness of the roof at its straight edge, not a red return across the opening.
    side(deck,inner[-1],inner[0],top,top+deck_h)
    curved_line = LineString(inner)
    ribs = max(2,round(curved_line.length/spec['rib_pitch_m']))
    for i in range(1,ribs):
        at = i*curved_line.length/ribs
        p,q = (curved_line.interpolate(at+s).coords[0] for s in (-.08,.08))
        ux,uy = q[0]-p[0], q[1]-p[1]; span = math.hypot(ux,uy)
        nx,ny = -uy/span*.13,ux/span*.13   # into the court, away from the red outer skin
        rib = Polygon([p,q,(q[0]+nx,q[1]+ny),(p[0]+nx,p[1]+ny)])
        walls(out.part('alu-grey'),rib,top+deck_h,top+rise-.06,occlude_foot=False)
        flat(out.part('alu-grey'),rib,top+rise-.06)
    spine = spec['joined_spine']; half, depth = spine['length_m']/2, spine['depth_m']
    def member(x0,y0,x1,y1,z0,z1):
        poly = Polygon([xy(x0,y0),xy(x1,y0),xy(x1,y1),xy(x0,y1)])
        if not safe.covers(poly):
            raise ValueError('theatre gallery exceeds its mapped roof')
        grey = out.part('paint-grey')
        walls(grey,poly,z0,z1,occlude_foot=False); flat(grey,poly,z1)
        if z0 > top: flat(grey,poly,z0,up=False)
    beam_top, beam_depth = top+rise+.22,.30
    for v in (0,depth-.25):
        member(-half,v,half,v+.25,beam_top-beam_depth,beam_top)
    count = max(2,round(2*half/spine['pitch_m']))
    for i in range(count+1):
        u = -half+.11+(2*half-.22)*i/count
        member(u-.11,.25,u+.11,depth-.25,beam_top-beam_depth,beam_top)
        if i%2 == 0 or i == count:
            for v in (0,depth-.25):
                member(u-.11,v,u+.11,v+.25,top,beam_top-beam_depth)


def features(out, grammar, forms, signs=None):
    for spec in grammar.get('public_hall_details', []):
        if spec['source_form'] not in forms:
            raise ValueError(f'{out.id}: unknown mapped hall form {spec["source_form"]}')
        form = forms[spec['source_form']]
        if spec['kind'] == 'portal': portal(out, spec, form, signs)
        elif spec['kind'] == 'podium-cladding': podium_cladding(out, spec, form)
        elif spec['kind'] == 'stone-screen': stone_screen(out, spec, form)
        elif spec['kind'] == 'glazed-hood': glazed_hood(out, spec, form)
        elif spec['kind'] == 'roof-arc': roof_arc(out, spec, form)
        else: raise ValueError(f'{out.id}: unsupported hall detail {spec["kind"]}')

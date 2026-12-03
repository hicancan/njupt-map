"""Fixed exterior finishes on mapped residence envelopes."""
from itertools import pairwise
from math import atan2, ceil, floor, hypot

from shapely.geometry import LineString, Point, Polygon

from .mesh import Part, box, flat, rings, walls


def detail_for(profile, record, grammar):
    detail = dict(profile.get('detail', {}))
    for item in profile.get('group_details', ()):
        if record.get('group') in item['groups']:
            detail.update(item['detail'])
    return {**detail, **grammar.get('exterior_detail', {})}


def solar_bank(p):
    """Four-sided, single-pitch collectors; the low edge faces local +Y."""
    w, d, rise, foot = (p[k] for k in ('w_m', 'd_m', 'rise_m', 'foot_m'))
    modules = p['modules']
    if type(modules) is not int or modules < 1 or min(w/modules, d) < .4 or min(rise, foot) <= .1:
        raise ValueError('solar bank requires space for separated modules and footings')
    metal, cells = Part('metal'), Part('cells')
    def z(y):
        return foot + (.5-y/d)*rise
    def plate(x0, x1, y0, y1, height):
        return [(x, y, z(y)+height) for x, y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
    rim = plate(-w/2, w/2, -d/2, d/2, 0.)
    under = [(x,y,h-.07) for x,y,h in rim]
    def quad(part, q):
        part.quad(*q, *[(x,y) for x,y,_ in q])
    quad(metal, rim)
    quad(metal, list(reversed(under)))
    for i in range(4):
        j = (i+1) % 4
        quad(metal, [under[i],under[j],rim[j],rim[i]])
    unit = w/modules
    for i in range(modules):
        x = -w/2+i*unit
        quad(cells, plate(x+.044,x+unit-.044,-d/2+.04,d/2-.04,.018))
    for x in (-w*.4, w*.4):
        for y in (-d*.36, d*.36):
            box(metal,x-.05,y-.05,0.,x+.05,y+.05,z(y)-.06)
    return {'metal': metal, 'cells': cells}


def solar_rows(out, roof, z, normal, spec):
    """Place whole banks on the exposed main roof only, with a gap to every rim."""
    from .building import Placement
    nx, ny = normal
    tx, ty = ny, -nx
    ox, oy = roof.centroid.coords[0]
    def here(u, v):
        return ox+u*tx+v*nx, oy+u*ty+v*ny
    def axis_range(x, y):
        values = [(px-ox)*x+(py-oy)*y for px,py in roof.exterior.coords]
        return min(values), max(values)
    u0,u1 = axis_range(tx,ty)
    v0,v1 = axis_range(nx,ny)
    params = spec['bank']
    w,d,gap = params['w_m'],params['d_m'],spec['gap_m']
    n = floor(((u1-u0)*spec['run_fraction']+gap)/(w+gap))
    deck = roof.buffer(-spec['clearance_m'], join_style=2)
    for fraction in spec['rows']:
        v = v0+(v1-v0)*fraction
        for i in range(n):
            u = (u0+u1)/2+(i-(n-1)/2)*(w+gap)
            hull = Polygon([here(u+du,v+dv) for du,dv in
                            ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))])
            if deck.covers(hull):
                x,y = here(u,v)
                out.placements.append(Placement('roof-solar-bank',params,x,y,z,atan2(-nx,ny)))


def intervals(geom):
    """Linear pieces of an edge inside a finish mask, ignoring point contacts."""
    if geom.is_empty:
        return
    if geom.geom_type == 'LineString':
        yield geom
    elif hasattr(geom, 'geoms'):
        for piece in geom.geoms:
            yield from intervals(piece)


def cladded_wall(out, polygon, lo, hi, full, floors, mask, base_material, spec):
    """Split the actual perimeter, not a second coplanar skin or an interior shaft."""
    fh = full/floors
    for _, ring in rings(polygon):
        for a,b in pairwise(ring):
            line = LineString([a,b])
            length = line.length
            if length < 1.e-6:
                continue
            cuts = {0., length}
            for run in intervals(line.intersection(mask)):
                cuts.update(line.project(Point(xy)) for xy in (run.coords[0],run.coords[-1]))
            for u,v in pairwise(sorted(cuts)):
                if v-u < 1.e-6:
                    continue
                core = mask.covers(line.interpolate((u+v)/2))
                left,right = (line.interpolate(i).coords[0] for i in (u,v))
                heights = {lo,hi}
                if core:
                    for j in range(1,floors+1):
                        heights.update(h for h in (j*fh-spec['band_m'],j*fh) if lo<h<hi)
                for z0,z1 in pairwise(sorted(heights)):
                    mid = (z0+z1)/2
                    level = ceil(mid/fh)
                    in_band = level<=floors and level*fh-mid < spec['band_m']
                    material = (spec['band'] if in_band else spec['wall']) if core else base_material
                    foot = .55 if z0<=.01 else 1.
                    out.part(material).quad((*left,z0),(*right,z0),(*right,z1),(*left,z1),
                                            (u,z0),(v,z0),(v,z1),(u,z1),(foot,foot,1.,1.))


def edge_box(part, a, b, x0, x1, d0, d1, z0, z1):
    """Solid member in the edge's metre frame; outward is to the right of a -> b."""
    l = hypot(b[0]-a[0], b[1]-a[1])
    tx,ty = (b[0]-a[0])/l,(b[1]-a[1])/l
    def point(x,d):
        return a[0]+tx*x+ty*d, a[1]+ty*x-tx*d
    rect = Polygon([point(x,d) for x,d in ((x0,d0),(x1,d0),(x1,d1),(x0,d1))])
    walls(part,rect,z0,z1,occlude_foot=False)
    flat(part,rect,z1)
    flat(part,rect,z0,up=False)


def bay_centres(length, n, pair_shift=0.):
    """Closer pairs of openings, with enough masonry left for an alternating vent pier."""
    for i in range(n):
        shift = pair_shift if i%2==0 and i+1<n else -pair_shift if i%2 else 0.
        yield (i+.5)*length/n + shift


def courtyard_frame(out, bands, full, floors, normal, profile, spec):
    """A single open feature on one authored front, not a repeated treatment of each room."""
    from .residence import polygons
    first, span = spec['first_storey'], spec['storeys']
    if first<2 or first+span>floors+1:
        raise ValueError('courtyard frame requires complete upper storeys')
    fh = full/floors
    lo,hi = (first-1)*fh,(first-1+span)*fh
    plans = [plan for bottom,top,plan in bands if bottom < hi and top > lo]
    candidates = []
    for g in polygons(plans[0]):
        for a,b in pairwise(next(rings(g))[1]):
            dx,dy = b[0]-a[0],b[1]-a[1]
            length = hypot(dx,dy)
            if length < 15 or (dy*normal[0]-dx*normal[1])/length<.78:
                continue
            n = floor((length-1.05)/profile['pitch_m'])
            if n < spec['bays']+2 or not all(p.buffer(.06).covers(LineString([a,b])) for p in plans):
                continue
            candidates.append((length,a,b,n))
    if not candidates:
        raise ValueError(f'{out.id}: no full-height frontage for the courtyard frame')
    length,a,b,n = max(candidates)
    unit, width = length/n,spec['bays']
    start = max(1,min(n-width-1,round(n*spec['centre_fraction']-width/2)))*unit
    end = start+width*unit
    part = out.part(spec['material'])
    t,r = spec['pier_m'],spec['beam_m']
    face = profile['balcony_m']+spec['proud_m']
    for i in range(span+1):
        z = lo+i*fh
        edge_box(part,a,b,start-t/2,end+t/2,.06,face,z-r/2,z+r/2)
    for k in spec['pier_bays']:
        x = start+k*unit
        for i in range(span):
            edge_box(part,a,b,x-t/2,x+t/2,.06,face,lo+i*fh+r/2,lo+(i+1)*fh-r/2)

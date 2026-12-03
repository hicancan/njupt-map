"""Facade bays and rooftop duct banks attached to a single mapped academic mass."""
from __future__ import annotations

import math
from itertools import pairwise

import numpy as np
from shapely.geometry import LineString, Point, Polygon

from .mesh import Part, box, rings


def mapped_shells(bid, polygon, masses, courtyard_override=None):
    """Use the mapped wall line only for a single-mass detailed rendering.

    The coarse forms, map topology and camera controls remain untouched. An optional
    roof-photo correction modifies one existing interior ring in campus metres.
    """
    from .building import CAP_M
    bodies = [(base, top) for _, base, top in masses if top - base >= CAP_M]
    if len(bodies) != 1 or not isinstance(polygon, Polygon) or not polygon.is_valid:
        raise ValueError(f'{bid}: mapped footprint requires one polygon and one body')
    if courtyard_override is not None:
        i = courtyard_override['ring']
        if type(i) is not int or i < 0 or i >= len(polygon.interiors):
            raise ValueError(f'{bid}: courtyard ring does not exist')
        holes = [list(r.coords)[:-1] for r in polygon.interiors]
        delta = np.asarray(courtyard_override['offset_from_original_vertices_m'], float)
        if delta.shape != (len(holes[i]), 2) or not np.isfinite(delta).all():
            raise ValueError(f'{bid}: invalid courtyard vertex offsets')
        before = polygon.interiors[i]
        holes[i] = (np.asarray(holes[i]) + delta).tolist()
        new = Polygon(polygon.exterior.coords, holes)
        if (new.is_empty or not new.is_valid or new.area <= 0 or len(new.interiors) != len(holes)
                or Polygon(before).exterior.is_ccw != Polygon(holes[i]).exterior.is_ccw):
            raise ValueError(f'{bid}: corrected courtyard crosses or invalidates its shell')
        polygon = new
    return [(polygon, *bodies[0])]


def _world_box(part, origin, tangent, x0, x1, d0, d1, z0, z1):
    """Place a closed rectangular solid. d is positive towards the outer wall normal."""
    if x1 <= x0 or d1 <= d0 or z1 <= z0:
        raise ValueError('architectural panel dimensions must be positive')
    scratch = Part('')
    box(scratch, x0, -d1, z0, x1, -d0, z1, bottom=True)
    x, y = origin
    dx, dy = tangent
    part.positions.extend((x + dx*u-dy*v, y + dy*u+dx*v, z) for u, v, z in scratch.positions)
    part.uvs.extend(scratch.uvs)
    part.ao.extend(scratch.ao)


def _edge(polygon, anchor, kind):
    p = Point(polygon.centroid.x+anchor[0], polygon.centroid.y+anchor[1])
    edges = [(LineString([a,b]).distance(p), a, b) for k,r in rings(polygon) if k == kind
             for a,b in pairwise(r) if math.dist(a,b) > 2.]
    if not edges:
        raise ValueError(f'no usable {kind} face for an architectural panel')
    distance,a,b = min(edges)
    if distance > 3.:
        raise ValueError(f'wall anchor misses its {kind} face by {distance:.1f} m')
    length = math.dist(a,b)
    return a, ((b[0]-a[0])/length,(b[1]-a[1])/length), length


def panel_regions(polygon, panels):
    """Wall-local extents reserved by an observed panel in place of standard bays."""
    result = []
    for spec in panels:
        a, axis, length = _edge(polygon,spec['near_m'],spec.get('ring','outer'))
        u, v = spec['span']
        result.append((a,axis,u*length,v*length,*spec['z_m']))
    return result


def panel_replaces_bay(regions, x, y, z, width, height):
    for (ax,ay),(dx,dy),lo,hi,bottom,top in regions:
        vx,vy=x-ax,y-ay
        along=vx*dx+vy*dy
        if (abs(vx*dy-vy*dx)<.12 and along+width*.5>lo+.02 and along-width*.5<hi-.02
                and z+height>bottom+.02 and z<top-.02):
            return True
    return False


def facade_panel(out, polygon, spec):
    a, tangent, length = _edge(polygon,spec['near_m'],spec.get('ring','outer'))
    start, end = spec.get('span', [0.,1.])
    bottom, top = spec['z_m']
    if not 0 <= start < end <= 1 or top <= bottom:
        raise ValueError(f'{out.id}: invalid facade panel extent')
    x0,x1 = length*start, length*end
    rows, cols = spec['grid']
    if any(type(n) is not int or n < 1 for n in (rows, cols)):
        raise ValueError('invalid panel grid')
    def cub(mat, l,r, back,front, lo,hi):
        _world_box(out.part(mat),a,tangent,l,r,back,front,lo,hi)
    # A single opaque dark backspan screens the ordinary shallow windows behind it.
    glass = spec.get('back','glass-dark')
    metal = spec['frame']
    vertical,horizontal = spec['ribs_m']
    depth = spec.get('projection_m',.4)
    cub(glass,x0,x1,.13,.17,bottom,top)
    for i in range(cols+1):
        x = x0+(x1-x0)*i/cols
        cub(metal,max(x0,x-vertical/2),min(x1,x+vertical/2),.17,depth,bottom,top)
    for i in range(rows+1):
        z = bottom+(top-bottom)*i/rows
        cub(metal,x0,x1,.17,depth+.015,max(bottom,z-horizontal/2),min(top,z+horizontal/2))
    if spec.get('subframe'):
        sub = spec['subframe']
        width = sub['mullion_m']
        fraction = sub['sill_frac']
        if width <= 0 or not 0 < fraction < 1:
            raise ValueError(f'{out.id}: invalid secondary window grid')
        # A continuous finer metal sash sits just in front of the dark glass,
        # behind the heavy major mullions instead of a second coincident pane.
        for j in range(cols):
            for k in range(1, sub.get('columns', 2)):
                u = x0+(x1-x0)*(j+k/sub.get('columns', 2))/cols
                cub(sub['material'],u-width/2,u+width/2,.171,.204,bottom,top)
        for j in range(rows):
            for at in ([fraction] if 'rows' not in sub else
                       [k/sub['rows'] for k in range(1,sub['rows'])]):
                zz = bottom+(top-bottom)*(j+at)/rows
                cub(sub['material'],x0,x1,.171,.206,zz-width/2,zz+width/2)



def _tube(part, a, b, radius, sides=10):
    a,b = np.array(a,float),np.array(b,float)
    direction = b-a
    length = np.linalg.norm(direction)
    if not np.isfinite(length) or length < 1.e-5 or not math.isfinite(radius) or radius <= 0:
        raise ValueError('zero length pipe')
    direction /= length
    axis = np.array([0.,0.,1.]) if abs(direction[2]) < .9 else np.array([1.,0.,0.])
    u = np.cross(direction,axis); u /= np.linalg.norm(u)
    v = np.cross(direction,u)
    offsets=[radius*(u*math.cos(t*math.tau/sides)+v*math.sin(t*math.tau/sides)) for t in range(sides)]
    for i,s in enumerate(offsets):
        t=offsets[(i+1)%sides]
        part.quad(tuple(a+s),tuple(a+t),tuple(b+t),tuple(b+s),(0.,0.),(radius,0.),(radius,length),(0.,length))
        uv1,uv2=(float(s@u),float(s@v)),(float(t@u),float(t@v))
        part.tri(tuple(a),tuple(a+t),tuple(a+s),(0.,0.),uv2,uv1)
        part.tri(tuple(b),tuple(b+s),tuple(b+t),(0.,0.),uv1,uv2)


def duct_bank(out, polygon, elevation, spec):
    """Follow two service trunks with lateral drops onto supporting roof panels."""
    a,b=np.array(spec['line_uv_m'],float)
    yaw=math.radians(spec['yaw_deg'])
    basis=np.array([[math.cos(yaw),-math.sin(yaw)],[math.sin(yaw),math.cos(yaw)]])
    origin=np.array(polygon.centroid.coords[0])
    start, end = origin+basis@a, origin+basis@b
    vec=end-start; total=np.linalg.norm(vec); width=spec['half_width_m']
    if (not np.isfinite(total) or total<=0 or not math.isfinite(width) or width<=0
            or type(spec['stations']) is not int or spec['stations']<1):
        raise ValueError('invalid duct bank dimensions or station count')
    axis=vec/total; side=np.array([-axis[1],axis[0]])
    def loc(s,v): return start+axis*s+side*v
    base=Polygon([loc(0,-width),loc(total,-width),loc(total,width),loc(0,width)])
    if not polygon.covers(base):
        raise ValueError(f'{out.id}: service bank crosses the roof edge or atrium')
    z=elevation
    metal=out.part('paint-grey'); foot=out.part('stone-dark-grey'); bright=out.part('concrete-light')
    for sign in (-1,1):
        v=sign*width*.46
        def point(s,w,h): return (*loc(s,w), z+h)
        _tube(metal,point(0,v,1.55),point(total,v,1.55),.55)
        for i in range(spec['stations']):
            s=(i+.5)*total/spec['stations']
            at=v+sign*width*.36
            bend=.58
            topz=2.0
            # Galvanized branches turn through a quarter bend down to each cabinet.
            _tube(bright,point(s,v,1.55),point(s,v+sign*.48,topz),.29)
            _tube(bright,point(s,v+sign*.48,topz),point(s,at-sign*bend,topz),.29)
            chain=[point(s,at-sign*bend+sign*bend*math.sin(t),topz-bend+bend*math.cos(t))
                   for t in np.linspace(0.,math.pi/2,6)]
            for aa,bb in pairwise(chain):
                _tube(bright,aa,bb,.29,8)
            _tube(bright,chain[-1],point(s,at,.83),.29)
            _world_box(foot,tuple(loc(s,at)),axis,-1.04,1.04,-.73,.73,z,z+.16)
            _world_box(metal,tuple(loc(s,at)),axis,-.95,.95,-.64,.64,z+.16,z+.83)
            if i%3==1:
                # The photograph resolves header boxes and broad circular outlets;
                # their internal machinery and exact counts are intentionally absent.
                _world_box(foot,tuple(loc(s,v)),axis,-1.24,1.24,-.7,.7,z,z+.24)
                _world_box(metal,tuple(loc(s,v)),axis,-1.15,1.15,-.65,.65,z+.24,z+1.45)
                _tube(bright,point(s,v,1.45),point(s,v,2.85),.66)
                _tube(foot,point(s,v,2.81),point(s,v,2.89),.78)
        for frac in (.12,.84):
            s=frac*total
            _tube(bright,point(s,v,1.55),point(s,v,2.65),.55)
            _tube(metal,point(s,v,2.63),point(s,v,2.85),.70)
            _world_box(foot,tuple(loc(s,v)),axis,-.27,.27,-.34,.34,z,z+1.15)


def wall_relief(out, polygon, spec):
    """Local, closed pieces of masonry; unlike a bay panel, no glass is implied."""
    a, axis, length = _edge(polygon, spec['near_m'], spec.get('ring', 'outer'))
    lo, hi = spec['span']
    if not 0 <= lo < hi <= 1:
        raise ValueError('wall relief must lie on its mapped edge')
    back, front = spec['depth_m']
    toe, top = spec['z_m']
    _world_box(out.part(spec['material']), a, axis, lo*length, hi*length,
               back, front, toe, top)


def glass_hood(out, polygon, spec):
    """A thin canopy on projecting metal brackets; the approach is left clear."""
    a, axis, length = _edge(polygon, spec['near_m'], 'outer')
    along = spec['along'] * length
    w, d, z = spec['w_m'], spec['depth_m'], spec['soffit_m']
    if min(w, d, z) <= 0 or not w/2 <= along <= length-w/2:
        raise ValueError('entry hood does not fit its mapped wall')
    def solid(mat, lo, hi, rear, front, toe, top):
        _world_box(out.part(mat), a, axis, along+lo, along+hi, rear, front, toe, top)
    solid('glass-blue', -w/2, w/2, .04, d, z, z+.075)
    solid('alu-grey', -w/2, w/2, d-.055, d+.01, z-.025, z+.095)
    for x in (-w*.43, 0., w*.43):
        solid('alu-grey', x-.055, x+.055, .04, d, z-.11, z)
        def point(depth, h):
            u = along+x
            return (a[0]+axis[0]*u+axis[1]*depth,
                    a[1]+axis[1]*u-axis[0]*depth, h)
        _tube(out.part('alu-grey'), point(.05, z+d*.34), point(d*.84, z+.1), .035, 6)


def detail(out, polygon, elevation, config):
    for spec in config.get('panels',[]):
        facade_panel(out,polygon,spec)
    for spec in config.get('wall_reliefs', []):
        wall_relief(out, polygon, spec)
    for spec in config.get('entry_hoods', []):
        glass_hood(out, polygon, spec)
    for spec in config.get('titles',[]):
        facade_title(out,polygon,spec)
    for spec in config.get('service_banks',[]):
        duct_bank(out,polygon,elevation,spec)


# Original single-line study of the two clearly legible characters. No traced
# photograph, font asset, sign texture or unconfirmed continuation is included.
_STROKES = {
    '文': [[(.46,.90),(.52,.77)],[(.09,.71),(.90,.71)],
          [(.70,.69),(.62,.51),(.46,.30),(.18,.12)],
          [(.30,.65),(.42,.45),(.62,.27),(.87,.12)]],
    '科': [[(.50,.86),(.33,.80),(.11,.76)],[(.09,.61),(.48,.61)],
          [(.33,.80),(.33,.12)],[(.31,.58),(.20,.43),(.09,.31)],
          [(.34,.53),(.48,.38)],[(.55,.80),(.68,.68)],[(.53,.59),(.66,.49)],
          [(.48,.33),(.91,.42)],[(.78,.89),(.78,.10)]],
}


def facade_title(out, polygon, spec):
    from shapely import affinity,union_all
    from .site_furniture import extrude
    a,tangent,length=_edge(polygon,spec['near_m'],'outer')
    h,gap=spec['cap_height_m'],spec.get('leading_m',.18)
    if h<=0 or gap<0 or not 0<spec['along']<1:
        raise ValueError('invalid building name placement')
    d=.35; a=(a[0]+tangent[1]*d,a[1]-tangent[0]*d)
    target=out.part(spec['material'])
    for i,glyph in enumerate(spec['confirmed_chars']):
        if glyph not in _STROKES: raise ValueError(f'unsupported facade glyph {glyph}')
        strokes=union_all([LineString(line).buffer(.049,cap_style=2,join_style=2) for line in _STROKES[glyph]])
        x=length*spec['along']-.5*h
        z=spec['top_m']-h-i*(h+gap)
        profile=affinity.translate(affinity.scale(strokes,h,h,origin=(0,0)),x,z)
        part=Part(target.material); extrude(part,profile,.045)
        dx,dy=tangent
        target.positions.extend((a[0]+dx*u-dy*v,a[1]+dy*u+dx*v,w) for u,v,w in part.positions)
        target.uvs.extend(part.uvs);target.ao.extend(part.ao)

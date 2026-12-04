"""Recognize an authored bridge *above* water; never treat the water as dry ground.

Reconstruct the swept outline from author geometry and dimensions, without
using the compiler's output as the expected presence, height or footprint.
"""
from math import ceil, hypot

from shapely import get_parts, union_all
from shapely.geometry import Point, Polygon


def registered_bridge(axis, check_axis, raw_water, spec):
    if axis.hausdorff_distance(check_axis) > .20:
        raise ValueError("independent crossing reference no longer agrees with its alignment")
    crossing=axis.intersection(raw_water)
    if crossing.geom_type!="LineString" or crossing.length<=0:
        raise ValueError("registered bridge must have a single continuous water crossing")
    s0,s1=sorted(axis.project(Point(xy)) for xy in (crossing.coords[0],crossing.coords[-1]))
    start=max(0.,s0-spec['extension_m']); end=min(axis.length,s1+spec['extension_m'])
    count=ceil((end-start)/2.5)
    stations=sorted({s0,s1,start,end,*(start+i*(end-start)/count for i in range(1,count))})

    def limits(d):
        a=axis.interpolate(max(0.,d-.25)); b=axis.interpolate(min(axis.length,d+.25)); p=axis.interpolate(d)
        dx,dy=b.x-a.x,b.y-a.y
        factor=spec['deck_m']/(2*hypot(dx,dy))
        return [(p.x+sign*factor*dy,p.y-sign*factor*dx) for sign in (-1.,1.)]

    strips=[]
    for a,b in zip(stations,stations[1:]):
        a0,a1=limits(a); b0,b1=limits(b)
        strips.append(Polygon([a0,a1,b1,b0]))
    middle=(s0+s1)/2
    return {"footprint":union_all(strips),"crossing_m":crossing.length,
            "mid_line":[list(axis.interpolate(middle+d).coords[0]) for d in (0.,.35)],
            "crossing_line":[list(axis.interpolate(d).coords[0]) for d in stations]}


def _polys(g):
    if g.geom_type=='Polygon':
        if not g.is_empty and g.area>1e-10:yield g
    elif g.geom_type in ('GeometryCollection','MultiPolygon'):
        for p in get_parts(g):yield from _polys(p)


def inspect_overwater(polys, triangles, index, known, bridge, waters, *, grid_step_m):
    """Only an explicitly registered water ID can have its declared deck over it.

    Check XY to the worst diagonal rounding of one encoded XY vertex, and Z
    above water to at least the authored full slab thickness. Retain raw XY
    spill *before* quantization allowance, actual Z extrema and raw area.
    An undeclared water, surface-level 'deck', or a second stacked support
    fails even if all of the centre probes happen to miss it.
    """
    band=grid_step_m*2**.5/2
    assigned=waters[bridge['water']] if bridge is not None else Polygon()
    projected=bridge['footprint'] if bridge is not None else Polygon()
    allowed=projected.buffer(band+1e-9)
    wet_pieces=[]; outsider=[]; clearance=[]; raw_out=[]
    for i in index.query(known,predicate='intersects'):
        tri=triangles[i]
        for part in _polys(polys[i].intersection(known)):
            wet_pieces.append(part)
            if bridge is None:
                outsider.append(part);continue
            outsider.extend(_polys(part.difference(assigned)))
            portion=part.intersection(assigned)
            for cell in _polys(portion):
                outsider.extend(_polys(cell.difference(allowed)))
                raw_out.extend(_polys(cell.difference(projected)))
                x0,y0,z0=tri[0]; u=tri[1]-tri[0]; v=tri[2]-tri[0]
                det=u[0]*v[1]-u[1]*v[0]
                if abs(det)<1e-12:raise ValueError('unexpected zero-area physical triangle')
                for ring in (cell.exterior,*cell.interiors):
                    for x,y in ring.coords:
                        l=((x-x0)*v[1]-(y-y0)*v[0])/det
                        r=(u[0]*(y-y0)-u[1]*(x-x0))/det
                        clearance.append(float(z0+u[2]*l+v[2]*r-bridge['local_wl_m']))
    all_area=union_all(wet_pieces).area
    outside_area=union_all(outsider).area
    double_area=max(0.,sum(g.area for g in wet_pieces)-all_area)
    ok=outside_area<1e-5 and double_area<1e-5
    if bridge is not None:
        ok=bool(ok and clearance and min(clearance)>=bridge['thickness_m']-grid_step_m/2)
    return {'registered_way':None if bridge is None else bridge['way'],
            'registered_water':None if bridge is None else bridge['water'],
            'known_wet_support_raw_m2':round(all_area,7),'raw_outside_deck_xy_m2':round(union_all(raw_out).area,7),
            'one_vertex_xy_quantization_m':round(band,8),'unregistered_or_outside_quantized_deck_m2':round(outside_area,7),
            'stacked_support_xy_m2':round(double_area,7),'support_pieces':len(wet_pieces),
            'deck_slab_thickness_m':None if bridge is None else bridge['thickness_m'],
            'lowest_top_clearance_m':round(min(clearance),6) if clearance else None,
            'highest_top_clearance_m':round(max(clearance),6) if clearance else None,'pass':ok}

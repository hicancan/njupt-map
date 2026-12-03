"""Architectural runs and surface inlays attached to authoritative map geometry."""
from math import cos, sin, radians
from shapely import union_all
from shapely.geometry import Point, Polygon, box as rect, shape
from shapely.affinity import rotate, translate
from .mesh import cylinder, flat, walls


def slab(part, poly, low, high):
    walls(part, poly, low, high, occlude_foot=False)
    flat(part,poly,low,up=False)
    flat(part,poly,high)


def colonnade(out, feature, solids):
    # Work in horizontal metres relative to the west midpoint of this building's
    # solids. No second location for either the building or the gate is stored.
    bounds=union_all([g for g,_,_ in solids]).bounds
    ox,oy=bounds[0],(bounds[1]+bounds[3])/2
    a=radians(feature['heading_deg']); ca,sa=cos(a),sin(a)
    def world(u,v): return (ox+u*ca-v*sa,oy+u*sa+v*ca)
    def plan(u,v,uu,vv): return Polygon([world(u,v),world(uu,v),world(uu,vv),world(u,vv)])
    x0,x1=feature['span_m']; d=feature['width_m']/2
    z=feature['soffit_m'];th=feature['slab_m'];post=out.part('alu-grey')
    material=feature.get('material','concrete-light')
    slab(out.part(material),plan(x0,-d,x1,d),z,z+th)
    for x in feature['support_stations_m']:
        for y in (-d+.48,d-.48):
            cx,cy=world(x,y)
            cylinder(post,cx,cy,feature['post_radius_m'],feature.get('support_base_m',0),z,16,False)
    if feature.get('edge_beam_m'):
        beam=feature['edge_beam_m']
        for y in (-d,d-.20):
            slab(out.part('paint-grey'),plan(x0,y,x1,y+.20),z-beam,z)
    for x in feature.get('roof_ribs_m',[]):
        slab(out.part('alu-grey'),plan(x-.1,-d,x+.1,d),z+th,z+th+.20)


def surface_details(layers, local, spec, area):
    """Optional local markings; roads, buildings, greens and water retain their footprints."""
    if not spec: return []
    ids={f['properties']['id']:f for k in ('places','waters') for f in layers[k]}
    gate=local(shape(ids[spec['plaza_anchor']]['geometry']))
    lake=local(shape(ids[spec['shore_water']]['geometry']))
    sx,sy=gate.x,gate.y; heading=spec['plaza_axis_deg']
    def plaza(g): return translate(rotate(g,heading,origin=(0,0)),sx,sy)
    footprint=plaza(rect(*spec['plaza_bounds_m'])).intersection(area)
    nearby=footprint.buffer(12)
    occupied=[]
    for name in ('buildings','greens','waters','ways'):
        for f in layers[name]:
            if name=='ways' and f['properties']['kind'] not in ('service','tertiary','secondary','residential','living_street','unclassified'):continue
            g=local(shape(f['geometry']))
            if not g.intersects(nearby):continue
            if name=='ways': g=g.buffer(3.5 if f['properties']['kind']=='service' else 5.5)
            occupied.append(g)
    open_area=footprint.difference(union_all(occupied))
    out=[]
    def add(mat,g,z):
        if g.geom_type=='Polygon':
            if g.area>.035: out.append((mat,g,z))
        else:
            for part in getattr(g,'geoms',()): add(mat,part,z)
    add('paving-grey',open_area,.18)
    x0,y0,x1,y1=spec['plaza_bounds_m'];step=spec['paving_pitch_m']; width=spec['paving_joint_m']
    joints=[]; u=0
    while u<=max(-x0,x1):
        for uu in ([0] if u==0 else [-u,u]):
            joints.append(rect(uu-width/2,y0,uu+width/2,y1))
        u+=step
    v=y0
    while v<=y1:
        joints.append(rect(x0,v-width/2,x1,v+width/2));v+=step
    add('granite-grey',plaza(union_all(joints)).intersection(open_area),.21)
    # Only the hardscape shoreline visible beside the gate, not the vegetated
    # banks on the other sides of the lake. Use the actual waterline.
    shore=lake.buffer(spec['shore_width_m'],join_style=2).difference(lake)
    shore=shore.intersection(translate(rect(*spec['shore_clip_m']),sx,sy)).intersection(area)
    building_block=union_all([local(shape(f['geometry'])) for f in layers['buildings']])
    add('granite-grey',shore.difference(building_block),.18)
    pool=local(shape(ids[spec['basin_water']]['geometry']))
    add('granite-grey',pool.buffer(spec['basin_rim_m'],join_style=2).difference(pool).intersection(area),.24)
    return out

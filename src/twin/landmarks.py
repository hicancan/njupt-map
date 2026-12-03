"""Architectural runs and surface inlays attached to authoritative map geometry."""
from math import cos, sin, radians
from shapely import union_all
from shapely.geometry import Polygon, box as rect, shape
from shapely.affinity import rotate, translate
from . import lettering
from .mesh import cylinder, flat, walls


def slab(part, poly, low, high):
    walls(part, poly, low, high, occlude_foot=False)
    flat(part,poly,low,up=False)
    flat(part,poly,high)


def colonnade(out, feature, solids, signs=None):
    # Work in horizontal metres relative to the west midpoint of this building's
    # solids. No second location for either the building or the gate is stored.
    anchor_top = feature.get('anchor_mass_top_m')
    anchors = [g for g, _, top in solids if anchor_top is None or abs(top-anchor_top) < .005]
    if not anchors:
        raise ValueError(f'{out.id}: colonnade anchor elevation {anchor_top} m not found')
    bounds=union_all(anchors).bounds
    ox,oy=bounds[0],(bounds[1]+bounds[3])/2
    a=radians(feature['heading_deg']); ca,sa=cos(a),sin(a)
    def world(u,v): return (ox+u*ca-v*sa,oy+u*sa+v*ca)
    def plan(u,v,uu,vv): return Polygon([world(u,v),world(uu,v),world(uu,vv),world(u,vv)])
    interval = feature.get('slab_interval_m')
    if interval:
        z, top = interval
        matches = [g for g, b, t in solids if abs(b-z) < .005 and abs(t-top) < .005]
        if len(matches) != 1:
            raise ValueError(f'{out.id}: colonnade needs one mapped slab in {interval}')
        # The authored rectangular slab supplies the extents, level and
        # soffit for both levels of detail; do not extrude a duplicate slab.
        points = [(ca*(x-ox)+sa*(y-oy), -sa*(x-ox)+ca*(y-oy))
                  for x,y in matches[0].exterior.coords]
        x0,x1=min(u for u,_ in points),max(u for u,_ in points)
        v0,v1=min(v for _,v in points),max(v for _,v in points)
        if abs(v0+v1) > .08 or abs(matches[0].area / ((x1-x0)*(v1-v0)) - 1) > .01:
            raise ValueError(f'{out.id}: mapped slab must be rectangular on its colonnade axis')
        d=(v1-v0)/2; th=top-z
    else:
        x0,x1=feature['span_m']; d=feature['width_m']/2
        z=feature['soffit_m'];th=feature['slab_m']
        material=feature.get('material','concrete-light')
        slab(out.part(material),plan(x0,-d,x1,d),z,z+th)
    if 'square_post_m' in feature:
        colonnade_roof(out, feature, x0, x1, d, plan, z, th)
        if spec := feature.get('roof_sign'):
            name = lettering.get(signs or {}, spec['sign'])
            u = x0 + (x1-x0)*spec['along']
            inset = spec['inset_m']
            if not x0+name.width_m/2 < u < x1-name.width_m/2 or not 0 < inset < 2*d:
                raise ValueError(f'{out.id}: roof sign is outside the existing canopy')
            label = out.observation_part
            if label:
                out.observation_part = f'{label}-lettering'
            lettering.write(out.part(name.material), name, world(u,-d+inset), (ca,sa), z+th+spec['rise_m'])
            out.observation_part = label
        return
    post=out.part('alu-grey')
    rows = feature.get('support_cross_stations_m', (-d+.48, d-.48))
    if not rows or len(set(rows)) != len(rows) or any(abs(y) >= d for y in rows):
        raise ValueError(f'{out.id}: support rows must be distinct and under the slab')
    for x in feature['support_stations_m']:
        for y in rows:
            cx,cy=world(x,y)
            base = feature.get('support_base_m',0)
            if 'rectangular_post_m' in feature:
                w,h = feature['rectangular_post_m']
                slab(post,plan(x-w/2,y-h/2,x+w/2,y+h/2),base,z)
            else:
                cylinder(post,cx,cy,feature['post_radius_m'],base,z,16,False)
    if feature.get('edge_beam_m'):
        beam=feature['edge_beam_m']
        for y in (-d,d-.20):
            slab(out.part('paint-grey'),plan(x0,y,x1,y+.20),z-beam,z)
    for x in feature.get('roof_ribs_m',[]):
        half_width=feature.get('rib_width_m',.2)/2
        reach=feature.get('rib_depth_fraction',1.)*d
        slab(out.part('alu-grey'),plan(x-half_width,-reach,x+half_width,reach),z+th,z+th+.20)



def colonnade_roof(out, feature, x0, x1, half_depth, plan, soffit, thickness):
    """A continuous slab with square shafts, fascia/eaves and open roof edging."""
    d = half_depth
    z = soffit+thickness
    radius = feature['square_post_m']/2
    post = out.part('tile-warm-grey')
    cap = out.part('paint-grey')
    for x in feature['support_stations_m']:
        for y in (-d+feature['support_inset_m'], d-feature['support_inset_m']):
            slab(post, plan(x-radius,y-radius,x+radius,y+radius), 0, soffit)
            slab(cap, plan(x-radius-.12,y-radius-.12,x+radius+.12,y+radius+.12), soffit-.22, soffit)
    roof = out.part('roof-membrane')
    slab(roof, plan(x0+.3,-d+.36,x1-.3,d-.36), z, z+.08)
    # The pale lip projects beyond the wall plane. Above the slab the
    # observation shows open uprights, not an enclosed glazed storey.
    trim = out.part('tile-white')
    for sign in (-1,1):
        y = sign*d
        slab(trim, plan(x0-.2,y-.26,x1+.2,y+.26), z-.39, z-.10)
        rail = y-sign*.4
        slab(cap, plan(x0,rail-.055,x1,rail+.055), z+.57, z+.68)
        for i in range(14):
            x = x0+.12 + (x1-x0-.24)*i/13
            slab(cap, plan(x-.055,rail-.055,x+.055,rail+.055), z+.04, z+.57)
    for x in feature.get('roof_ribs_m',()):
        slab(trim, plan(x-.22,-d+.65,x+.22,d-.65), z+.08, z+.27)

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
    walk = spec.get('promenade')
    if walk:
        route = next(f for f in layers['ways'] if f['properties']['id'] == walk['ring_way'])
        rail = local(shape(route['geometry']))
        # The surveyed way traces the two sides; close it across the short
        # ends to represent the pedestrian deck visible behind the portal.
        promenade = Polygon(rail.coords)
        lo, hi = walk['north_m']
        podium = promenade.intersection(translate(rect(-100,lo,100,hi),sx,sy)).intersection(area)
        add('paving-grey',podium,.16)
        treads = []
        pitch = walk['tread_pitch_m']
        for j in range(int((hi-lo)/pitch)):
            v = lo+j*pitch
            for left in (-7.1, 4.9):
                treads.append(rect(left,v,left+2.2,v+.85))
        add('granite-grey',plaza(union_all(treads)).intersection(podium),.19)
    # Only the hardscape shoreline visible beside the gate, not the vegetated
    # banks on the other sides of the lake. Use the actual waterline.
    shore=lake.buffer(spec['shore_width_m'],join_style=2).difference(lake)
    shore=shore.intersection(translate(rect(*spec['shore_clip_m']),sx,sy)).intersection(area)
    building_block=union_all([local(shape(f['geometry'])) for f in layers['buildings']])
    add('granite-grey',shore.difference(building_block),.18)
    pool=local(shape(ids[spec['basin_water']]['geometry']))
    add('granite-grey',pool.buffer(spec['basin_rim_m'],join_style=2).difference(pool).intersection(area),.24)
    return out

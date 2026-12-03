"""Illustrative, bounded scene dressing on existing map features; no real occupants."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import math
import random

from shapely import STRtree, union_all
from shapely.affinity import rotate, translate
from shapely.geometry import Point, box as rect, shape as geom_shape

from .building import Placement
from .ground import STEP_M, polygons
from .mesh import Part, box, cylinder, flat
from .site_furniture import cycles, parking_layout


def lamp(_):
    metal, light = Part('post'), Part('glass')
    cylinder(metal,0.,0.,.072,0.,4.75,sides=7)
    box(metal,0.,-.045,4.56,.62,.045,4.65)
    box(metal,.41,-.145,4.59,.78,.145,4.72)
    box(light,.435,-.121,4.56,.755,.121,4.595,bottom=True)
    return {'post':metal,'glass':light}


def car(_):
    def strip(part, low, high, a,b, wa,wb):
        part.quad((a,-wa,high),(b,-wb,high),(b,wb,high),(a,wa,high),
                  (a,-wa),(b,-wb),(b,wb),(a,wa))
        for sign in (-1,1):
            part.quad((a,sign*wa,low),(b,sign*wb,low),(b,sign*wb,high),(a,sign*wa,high),
                      (a,low),(b,low),(b,high),(a,high))
    body, cabin, wheels = Part('shell'), Part('glazing'), Part('tire')
    # The body tapers toward its bumpers; the glass cabin is a low sloped frustum.
    strip(body,.31,.75,-2.12,-1.45,.71,.88)
    strip(body,.25,.75,-1.45,1.47,.88,.88)
    strip(body,.31,.75,1.47,2.12,.88,.71)
    for x, sign in ((2.12,1),(-2.12,-1)):
        body.quad((x,-.71,.31),(x,.71,.31),(x,.71,.75),(x,-.71,.75),
                  (0,0),(1,0),(1,1),(0,1))
    bottom = [(-1.28,-.76,.75),(.98,-.76,.75),(.98,.76,.75),(-1.28,.76,.75)]
    top = [(-.69,-.62,1.34),(.60,-.61,1.34),(.60,.61,1.34),(-.69,.62,1.34)]
    for j in range(4):
        k=(j+1)%4
        cabin.quad(bottom[j],bottom[k],top[k],top[j],(0,0),(1,0),(1,1),(0,1))
    body.quad(*top,(0,0),(1,0),(1,1),(0,1))
    for x in (-1.29,1.33):
        for sign in (-1,1):
            lo,hi=sorted((sign*.69,sign*.89))
            box(wheels,x-.235,lo,.035,x+.235,hi,.43)
    return {'shell':body,'glazing':cabin,'tire':wheels}


def person(params):
    clothes, shoes, head = Part('top'),Part('lower'),Part('head')
    h=params['height_m']
    box(shoes,-.10,-.145,0,.115,-.035,h*.54)
    box(shoes,-.145,.035,0,.10,.145,h*.53)
    box(clothes,-.105,-.179,h*.49,.133,.179,h*.83)
    box(clothes,-.02,-.228,h*.54,.079,-.155,h*.80)
    box(clothes,-.06,.155,h*.53,.052,.228,h*.79)
    cylinder(head,.023,0,.097,h*.838,h,sides=7)
    return {'top':clothes,'lower':shoes,'head':head}


def bloom(_):
    base, petals = Part('leaf'),Part('petal')
    cylinder(base,0.,0.,.22,0.,.12,sides=5)
    for j in range(5):
        ang=j*math.tau/5
        x,y=.15*math.cos(ang),.15*math.sin(ang)
        d=.075
        petals.tri((x-d,y,0.14),(x+d,y,.14),(x,y+d,.24),(0,0),(1,0),(1,1))
        petals.tri((x+d,y,.14),(x-d,y,.14),(x,y-d,.21),(0,0),(1,0),(1,1))
    return {'leaf':base,'petal':petals}


PREFABS = {
    'world-lamp': {'generator':'world-lamp','defaults':{},'materials':{'post':'paint-navy','glass':'concrete-light'}},
    'world-car-light': {'generator':'world-car','defaults':{},'materials':{'shell':'concrete-light','glazing':'paint-navy','tire':'stone-dark-grey'}},
    'world-car-dark': {'generator':'world-car','defaults':{},'materials':{'shell':'paint-navy','glazing':'stone-dark-grey','tire':'stone-dark-grey'}},
    'world-person-neutral': {'generator':'world-person','defaults':{},'materials':{'top':'paint-grey','lower':'paint-navy','head':'paving-grey'}},
    'world-person-warm': {'generator':'world-person','defaults':{},'materials':{'top':'sport-track','lower':'paint-navy','head':'paving-grey'}},
    'world-bloom-red': {'generator':'world-bloom','defaults':{},'materials':{'leaf':'sport-fence','petal':'lacquer-vermilion'}},
    'world-bloom-muted': {'generator':'world-bloom','defaults':{},'materials':{'leaf':'sport-fence','petal':'sport-track'}},
}
GENERATORS = {'world-lamp':lamp,'world-car':car,'world-person':person,'world-bloom':bloom}


def at(line, t, offset=0.):
    centre = line.interpolate(t)
    a,b = line.interpolate(max(0.,t-.40)),line.interpolate(min(line.length,t+.40))
    yaw = math.atan2(b.y-a.y,b.x-a.x)
    return Point(centre.x-offset*math.sin(yaw),centre.y+offset*math.cos(yaw)),yaw


def foot(point, yaw, length,width):
    return translate(rotate(rect(-length/2,-width/2,length/2,width/2),yaw,origin=(0,0),use_radians=True),point.x,point.y)


def lay(layers, local, campus, ground, spec, grounds, plaza_specs, plaza_parts, known_items):
    if not spec:
        return [], [], {}
    objects, beds, tally = [], [], Counter()
    rng=random.Random(spec['seed'])
    projected = lambda n: {f['properties']['id']:(f['properties'],local(geom_shape(f['geometry']))) for f in layers[n]}
    ways, greens = projected('ways'),projected('greens')
    # Imported tree locations stay fixed; add props around them rather than replanting.
    trunks=STRtree([Point(p.x,p.y) for p in known_items if p.component.startswith('tree-')])
    blocks = union_all([g for k in ('waters','buildings','sports') for _,g in projected(k).values()]).buffer(.39)
    authored_motor=[]
    for prop,line in ways.values():
        if rule:=ground['ways'].get(prop['kind']):
            if rule['material']=='asphalt' and line.intersects(campus):
                authored_motor.append(line.buffer(rule['width_m']/2+.16,cap_style=2,join_style=2))
    motor = union_all(authored_motor)
    occupied = []
    green_z = ground['order'].index('greens')*STEP_M
    way_z = ground['order'].index('ways')*STEP_M

    def clear(footprint, trees=.55):
        return (not blocks.intersects(footprint) and not motor.intersects(footprint)
                and not len(trunks.query(footprint.buffer(trees),predicate='intersects'))
                and not any(g.intersects(footprint) for g in occupied))

    def add(item,params,pt,z,yaw,shape,kind):
        objects.append(Placement(item,params,pt.x,pt.y,z,yaw))
        tally[kind]+=1
        occupied.append(shape)

    total_flower_area = 0.
    # Add low strips inside the mapped beds' parent greens; no assumed new curb.
    for strip in spec['flowers']:
        area = greens[strip['green']][1].difference(blocks).difference(motor).buffer(-.8)
        if area.is_empty:
            continue
        area=max(polygons(area),key=lambda p:p.area)
        boundary=list(area.minimum_rotated_rectangle.exterior.coords)
        a,b=max(zip(boundary,boundary[1:]),key=lambda pair:math.dist(*pair))
        yaw=math.atan2(b[1]-a[1],b[0]-a[0])
        middle=area.representative_point()
        axis = Point(math.cos(yaw),math.sin(yaw))
        for k in range(strip['layout_count']):
            t = (k-(strip['layout_count']-1)/2)*(strip['length_m']+2.3)
            center=Point(middle.x+axis.x*t,middle.y+axis.y*t)
            ribbon=foot(center,yaw,strip['length_m'],strip['width_m']).intersection(area)
            if ribbon.area < 3.:
                continue
            tally['flowerbeds']+=1;total_flower_area+=ribbon.area
            for p in polygons(ribbon):
                beds.append(('sport-fence',p,green_z+.045))
            for row in (-1,0,1):
                for j in range(math.ceil(strip['length_m']/.58)):
                    d = j*.58-strip['length_m']*.5+rng.uniform(-.1,.1)
                    o = row*.39+rng.uniform(-.06,.06)
                    pt=Point(center.x+axis.x*d-axis.y*o,center.y+axis.y*d+axis.x*o)
                    if not ribbon.contains(pt) or len(trunks.query(pt.buffer(.54),predicate='intersects')):
                        continue
                    add('world-bloom-red' if rng.random()<.68 else 'world-bloom-muted',{},pt,
                        green_z+.052,rng.uniform(-math.pi,math.pi),pt.buffer(.22),'flower_clumps')
    for run in spec['lamps']:
        _,line=ways[run['way']]
        limit=min(line.length,run.get('until_m',line.length))
        for d in range(7, round(limit)-3, run['step_m']):
            for off in (2.15,3.30,4.05,5.1):
                pt,yaw=at(line,d,off*run['side'])
                shape=pt.buffer(.28)
                if campus.covers(shape) and clear(shape):
                    add('world-lamp',{},pt,green_z,yaw-run['side']*math.pi/2,shape,'lamps')
                    break
    for run in spec['people']:
        p,line=ways[run['way']]
        limit=min(line.length,run.get('until_m',line.length))
        walk=ground['ways'][p['kind']]
        if walk['material']=='asphalt':
            raise ValueError('illustrative walkers must use an existing pedestrian path')
        for j in range(1,math.floor(limit/run['stride_m'])):
            if rng.random()>=run['occupancy']:
                continue
            for sign in (1,-1):
                pt,yaw=at(line,j*run['stride_m']+rng.uniform(-1.,1.),sign*walk['width_m']*.29)
                shape=pt.buffer(.32)
                if campus.covers(shape) and clear(shape):
                    add('world-person-neutral' if rng.random()<.62 else 'world-person-warm',
                        {'height_m':rng.choice((1.62,1.74))},pt,way_z+.012,
                        yaw+(math.pi if rng.random()<.44 else 0),shape,'walkers')
                    break
    plaza=union_all([g for mat,g,_ in plaza_parts if mat=='paving-grey'])
    p_specs={p['id']:p for p in plaza_specs}
    known_cycles=[foot(Point(p.x,p.y),p.yaw,1.78,.53).buffer(.09) for p in known_items if p.component.startswith('parked-cycle')]
    for p in grounds:
        if 'motor_bays' in p:
            _,slots=parking_layout(p['motor_bays'],layers,local,ground)
            tally['marked_car_slots']+=len(slots)
            for pt,yaw,bay in slots:
                shape=foot(pt,yaw,4.24,1.78)
                if (rng.random()<spec['parking_fraction'] and bay.covers(shape) and
                        not len(trunks.query(shape.buffer(.26),predicate='intersects'))):
                    add('world-car-light' if rng.random()<.62 else 'world-car-dark',{},pt,.157,yaw,shape,'parked_cars')
        if 'cycle_strips' in p and spec['more_library_cycles']:
            bonus=deepcopy(p['cycle_strips'])
            for row in bonus['rows']:
                row.update(seed=row['seed']+973,occupancy=.9)
            _,op=cycles(bonus,p_specs[p['forecourt']],layers,local,ground,plaza)
            for prop in op:
                if tally['added_cycles']>=spec['more_library_cycles']:
                    break
                shape=foot(Point(prop.x,prop.y),prop.yaw,1.78,.53).buffer(.08)
                if not any(shape.intersects(other) for other in known_cycles) and clear(shape,.4):
                    objects.append(prop)
                    tally['added_cycles']+=1
                    known_cycles.append(shape)
    tally['existing_library_cycles']=sum(p.component.startswith('parked-cycle') for p in known_items)
    return objects,beds,{**dict(tally),'flower_area_m2':total_flower_area,
        'scenario_not_live':True,'lamp_height_m':4.75,'car_dimensions_m':[4.24,1.78,1.34],
        'cycle_dimensions_m':[1.78,.53,1.032],'walker_heights_m':[1.62,1.74]}

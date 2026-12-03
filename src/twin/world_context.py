"""Off-campus render context and the existing lake crossing. No routing or pick IDs."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math

from shapely import union_all
from shapely.geometry import Point, shape

from .building import Placement
from .ground import STEP_M, polygons
from .mesh import Part, flat, rings, walls
from .sports import tiled_faces

# These are inexpensive display profiles, not surveyed elevations or land use.
_PROFILES = {
    'small': (1, 4.2, 'paint-grey', 'roof-membrane', .95, .92, 3.25),
    'residential': (6, 19.2, 'tile-warm-grey', 'roof-membrane', 1.45, 1.27, 3.45),
    'institutional': (4, 15.2, 'tile-white', 'roof-membrane', 1.85, 1.45, 4.0),
    'commercial': (4, 16.0, 'paving-grey', 'roof-membrane', 2.2, 1.52, 4.5),
    'large-hall': (3, 13.2, 'concrete-light', 'roof-membrane', 2.4, 1.58, 5.5),
    'ordinary': (3, 10.8, 'tile-warm-grey', 'roof-membrane', 1.60, 1.30, 3.8),
}


@dataclass
class World:
    faces: dict
    shells: list
    placements: list
    report: dict


def profile_kind(properties, area):
    name = properties.get('name', '')
    if area < 105:
        return 'small'
    if any(text in name for text in ('住宅', '公寓', '宿舍', '苑', '栋')):
        return 'residential'
    if any(text in name for text in ('商场', '商业', '办公', '酒店', '天地', '广场')):
        return 'commercial'
    if any(text in name for text in ('体育馆', '体育中心', '图书馆', '大礼堂', '博物馆', '餐厅')):
        return 'large-hall'
    if any(text in name for text in ('大学', '学院', '教学', '实训', '工程', '学校')):
        return 'institutional'
    return 'large-hall' if area > 2200 else 'ordinary'


def vertical_profile(properties, kind):
    fallback, height = _PROFILES[kind][:2]
    observed_h = properties.get('height_m')
    observed_n = properties.get('levels')
    if observed_h is not None and (not math.isfinite(observed_h) or observed_h <= 0):
        raise ValueError('invalid mapped context height')
    if observed_n is not None and (int(observed_n) != observed_n or observed_n < 1):
        raise ValueError('invalid mapped context floor count')
    levels = int(observed_n) if observed_n is not None else fallback
    if observed_h is not None:
        return float(observed_h), levels if observed_n else max(1, round(observed_h / (height/fallback))), 'height_m'
    if observed_n is not None:
        return levels * height / fallback, levels, 'levels'
    return height, levels, 'estimate'


def pane(params):
    """A two-triangle, shared display-only window. No emissive room/material."""
    p = Part('surface')
    w, h, z = params['width_m'] / 2, params['height_m'], params['mount_m']
    p.quad((w, 0, z), (-w, 0, z), (-w, 0, z+h), (w, 0, z+h),
           (0, 0), (2*w, 0), (2*w, h), (0, h))
    return {'surface': p}


# NJTS Instance.flags bit1: a world-only building in its own ground frame.
CONTEXT_BUILDING = 2


PREFABS = {
    'context-pane': {'generator':'context-pane','materials':{'surface':'paint-navy'},'defaults':{}},
}


def windows(poly, profile, height, levels, base_z=0.):
    _, _, _, _, width, wanted_height, pitch = profile
    storey = height / levels
    h = max(.4, min(wanted_height, storey*.49))
    stride = max(1, math.ceil(levels/8))
    for kind, ring in rings(poly):
        if kind != 'outer':
            continue
        for a, b in zip(ring, ring[1:]):
            dx, dy = b[0]-a[0], b[1]-a[1]
            edge = math.hypot(dx, dy)
            if edge < 6.8 or storey < 1.4:
                continue
            col = min(12, max(1, int((edge-2.0)/pitch)))
            spacing = (edge-1.8)/col
            w = min(width, spacing*.62)
            for i in range(col):
                t = (.9+(i+.5)*spacing)/edge
                x, y = a[0]+dx*t+.052*dy/edge, a[1]+dy*t-.052*dx/edge
                for j in range(0, levels, stride):
                    yield Placement('context-pane', {'width_m': w, 'height_m': h,
                                                       'mount_m': j*storey+(storey-h)*.55},
                                    x, y, base_z, math.atan2(dy, dx)-math.pi)


def _path_frame(line, d):
    p = line.interpolate(d)
    a, b = line.interpolate(max(0.,d-.25)),line.interpolate(min(line.length,d+.25))
    dx, dy = b.x-a.x, b.y-a.y
    n = math.hypot(dx, dy)
    if n < 1e-8:
        raise ValueError('degenerate tangent on authored lake crossing')
    return p.x, p.y, -dy/n, dx/n


def _span_strip(get, part, a, b, left, right, z0, z1):
    """A trapezoidal strip, with a top and both sides when depth is positive."""
    a0, a1, a2, a3 = (get(a, s, z) for s,z in ((left,z0),(right,z0),(left,z1),(right,z1)))
    b0, b1, b2, b3 = (get(b, s, z) for s,z in ((left,z0),(right,z0),(left,z1),(right,z1)))
    part.quad(a2,b2,b3,a3,(a,left),(b,left),(b,right),(a,right))
    if z1 > z0:
        part.quad(a0,a2,a3,a1,(left,z0),(left,z1),(right,z1),(right,z0))
        part.quad(b0,b1,b3,b2,(left,z0),(right,z0),(right,z1),(left,z1))
        part.quad(a0,b0,b2,a2,(a,z0),(b,z0),(b,z1),(a,z1))
        part.quad(a1,a3,b3,b1,(a,z0),(a,z1),(b,z1),(b,z0))
        part.quad(a0,a1,b1,b0,(a,left),(a,right),(b,right),(b,left))


def bridge(way, duplicate, lake, spec, road_z, output, terrain=None):
    if way.hausdorff_distance(duplicate) > .20:
        raise ValueError('the mapped bridge no longer agrees with its verified alignment')
    wet = way.intersection(lake)
    if wet.geom_type != 'LineString' or wet.length < 10. or way.length <= wet.length:
        raise ValueError('lake bridge requires a continuous mapped water crossing')
    shore = sorted(way.project(Point(x,y)) for x,y in (wet.coords[0],wet.coords[-1]))
    start, end = max(0.,shore[0]-spec['extension_m']),min(way.length,shore[1]+spec['extension_m'])
    dry_z = ((terrain.ground(*way.interpolate(d).coords[0]) for d in (start,end))
             if terrain is not None else (0.,0.))
    first,last = dry_z
    def graded(d):
        frac=(d-start)/(end-start)
        return first+(last-first)*frac+road_z+.015+spec['arch_rise_m']*math.sin(math.pi*frac)**2

    water_level = terrain.height(*wet.interpolate(.5,normalized=True).coords[0]) if terrain is not None else None
    # A later shared lake datum must not submerge the display deck. Keep dry
    # endpoints fixed, then ease any necessary rise over the dry approaches.
    lift = 0. if water_level is None else max(
        0., water_level+spec['deck_thickness_m']+.16-min(graded(s) for s in shore))
    if lift and min(shore[0]-start,end-shore[1]) < .01:
        raise ValueError('raised lake bridge requires both mapped dry approaches')

    def z(d):
        if not lift:
            return graded(d)
        u=min((d-start)/(shore[0]-start), (end-d)/(end-shore[1]), 1.)
        u=max(0.,u)
        return graded(d)+lift*u*u*(3.-2.*u)

    def point(d, offset, extra):
        x,y,nx,ny = _path_frame(way,d)
        return x+nx*offset,y+ny*offset,z(d)+extra

    def strip(a, b, mat, left, right, low, high):
        output(way.interpolate((a+b)/2), mat, lambda p:_span_strip(point,p,a,b,left,right,low,high))

    deck, road = spec['deck_m']/2,spec['carriage_m']/2
    h = spec['rail_h_m']
    count = math.ceil((end-start)/2.5)
    ds = sorted(set([start,end,*shore,*(start+(end-start)*i/count for i in range(1,count))]))
    for a, b in zip(ds,ds[1:]):
        strip(a,b,'concrete-light',-deck,deck,-spec['deck_thickness_m'],0)
        strip(a,b,'asphalt',-road,road,.013,.013)
        for edge in (-deck+.17,deck-.17):
            strip(a,b,'concrete-light',edge-.12,edge+.12,.045,.23)
            strip(a,b,'concrete-light',edge-.09,edge+.09,h-.15,h)
    # Simple inferred piers and open balustrade, without inventing support survey points.
    posts = math.ceil((shore[1]-shore[0]+2.)/spec['post_spacing_m'])
    for i in range(posts+1):
        d = shore[0]-1.+(shore[1]-shore[0]+2.)*i/posts
        for v in (-deck+.17,deck-.17):
            strip(d-.11,d+.11,'concrete-light',v-.10,v+.10,.23,h)
    pier_bottoms = []
    for q in spec['pier_fractions']:
        d = shore[0]+q*(shore[1]-shore[0])
        bottom = -1.45
        if water_level is not None:
            # The support visibly enters the same shared lake plane.
            bottom = min(bottom, water_level-z(d)-.40)
        strip(d-.39,d+.39,'shore-masonry',-road,road,bottom,-spec['deck_thickness_m']+.012)
        pier_bottoms.append(z(d)+bottom)
    report = {'span_m':end-start,'over_water_m':wet.length,'carriage_m':2*road,'deck_m':2*deck,
              'approach_z_m':[z(start),z(end)],'model_rise_m':spec['arch_rise_m'],'rail_h_m':h,
              'inferred_piers':len(pier_bottoms),'aligns_existing_way':True}
    if water_level is not None:
        report.update(shared_water_z_m=water_level,visual_pier_bottoms_z_m=pier_bottoms,
                      adaptation_rise_m=lift,
                      min_overwater_underside_clearance_m=min(z(s) for s in ds if shore[0]<=s<=shore[1])
                                                           -spec['deck_thickness_m']-water_level)
    return report


def layout(layers, local, campus, eager_area, ground, settings, chunk_m, terrain=None):
    if not settings:
        return World({}, [], [], {})
    faces = {}
    def out(where, material, build):
        cell = math.floor(where.x/chunk_m),math.floor(where.y/chunk_m)
        return build(faces.setdefault(cell,{}).setdefault(material,Part(material)))

    waters = {f['properties']['id']:local(shape(f['geometry'])) for f in layers['waters']}
    b = settings['bridge']
    lake = waters[b['water']]
    props, records, footprints, shells = [], [], [], []
    for f in layers['context_buildings']:
        prop, poly = f['properties'],local(shape(f['geometry']))
        if poly.is_empty or not poly.is_valid:
            raise ValueError(f"bad mapped context footprint: {prop['id']}")
        kind = profile_kind(prop, poly.area)
        profile = _PROFILES[kind]
        height, levels, source = vertical_profile(prop, kind)
        near = poly.distance(campus) <= settings['window_distance_to_campus_m'] or             poly.distance(lake) <= settings['window_distance_to_lake_m']
        centre = poly.representative_point()
        base_z = terrain.grade_range(poly)[0] if terrain is not None else 0.
        side, roof = Part(profile[2] if near else 'paint-grey'), Part(profile[3])
        for piece in polygons(poly):
            # Keep every original outline and courtyard at both levels of detail.
            walls(side,piece,base_z,base_z+height)
            flat(roof,piece,base_z+height)
        shells.append(((centre.x,centre.y,base_z),[side,roof]))
        prev = len(props)
        if near:
            for piece in polygons(poly):
                props.extend((pl,(centre.x,centre.y)) for pl in windows(piece,profile,height,levels,base_z))
        records.append({'id':prop['id'],'height_m':height,'levels':levels,
                        'height_basis':source,'base_z_m':base_z,'profile_hint':kind,'footprint_area_m2':round(poly.area,2),
                        'lod':'windowed' if near else 'shell','panes':len(props)-prev})
        footprints.append(poly)
    outside = union_all([campus,*footprints]).convex_hull.buffer(settings['road_margin_m'])
    # Retain only exterior portions not already delivered by eager; no new lines,
    # lane counts, crossings, route joins or fill across mapped water.
    permitted = outside.difference(eager_area).difference(union_all([*waters.values(),*footprints]))
    covered = defaultdict(list)
    lines = {}
    lengths = {}
    for f in layers['ways']:
        p = f['properties']; k = p['kind']
        line = local(shape(f['geometry']))
        if p['id'] in (b['way'],b['approach_check_way']):
            lines[p['id']] = line
        if k not in settings['road_classes'] or p.get('render') is False:
            continue
        if not line.intersects(permitted):
            continue
        rule = ground['ways'][k]
        pane = line.buffer(rule['width_m']/2,cap_style=2,join_style=2).intersection(permitted)
        if not pane.is_empty:
            covered[rule['material']].append(pane)
            metres = line.intersection(permitted).length
            if metres > 0.:
                lengths[p['id']] = metres
    road_z = ground['order'].index('ways')*STEP_M
    road_faces = [(material,g,road_z) for material,parts in sorted(covered.items())
                  for g in polygons(union_all(parts).simplify(.30,preserve_topology=True))]
    if terrain is None:
        road_groups = [(tiled_faces(road_faces,chunk_m),False)]
    else:
        # Respect the same terrain facets where controlled. Outside the domain,
        # use the conservative nearest boundary grade, not extrapolated slopes.
        supported = [(m,part,z) for m,g,z in road_faces
                     for part in polygons(g.intersection(terrain.domain))]
        beyond = [(m,part,z) for m,g,z in road_faces
                  for part in polygons(g.difference(terrain.domain))]
        road_groups = [(tiled_faces(supported,chunk_m,terrain),False),
                       (tiled_faces(beyond,chunk_m),True)]
    for cells,boundary_grade in road_groups:
        for (i,j), mats in cells.items():
            for mat, part in mats.items():
                dest = faces.setdefault((i,j),{}).setdefault(mat,Part(mat))
                dest.positions += ([(x,y,z+terrain.ground(x,y)) for x,y,z in part.positions]
                                    if boundary_grade else part.positions)
                dest.uvs += part.uvs
                dest.ao += part.ao
    bridge_report = bridge(lines[b['way']],lines[b['approach_check_way']],lake,b,road_z,out,terrain)
    return World(faces,shells,props,{'context_count':len(records),'heights':dict(Counter(x['height_basis'] for x in records)),
        'lod_counts':dict(Counter(x['lod'] for x in records)),'panes':len(props),
        'exterior_road_segments':len(lengths),'exterior_centreline_km':sum(lengths.values())/1000.,
        'exterior_rendered_road_area_m2':sum(poly.area for _,poly,_ in road_faces),
        'bridge':bridge_report,'records':records})

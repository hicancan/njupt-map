"""Public plaza and planting patches constrained to named map features."""
from shapely import union_all
from shapely.geometry import LineString, Polygon, box, shape


def selected(layer, keys, local):
    by_id = {f['properties']['id']:f for f in layer}
    for key in keys:
        if key not in by_id:
            raise ValueError(f'missing forecourt map feature: {key}')
        yield local(shape(by_id[key]['geometry']))


def rail(parts):
    # Maps split a single pavement edge at crossings and entrances; retain
    # each original bend instead of replacing the plaza by a bounding box.
    result = []
    for part in parts:
        points = list(part.coords)
        if result:
            dx = lambda p:(p[0]-result[-1][0])**2+(p[1]-result[-1][1])**2
            if dx(points[-1]) < dx(points[0]):
                points.reverse()
            if dx(points[0]) > 1.:
                raise ValueError('discontinuous forecourt boundary')
        result.extend(points[1:] if result else points)
    return result


def layout(layers, local, entries, ground_rules=None):
    pieces, beds = [], []
    for entry in sorted(entries,key=lambda e:e['id']):
        a,b = [rail(selected(layers['ways'],keys,local)) for keys in entry['rails']]
        distances=lambda p,q:(p[0]-q[0])**2+(p[1]-q[1])**2
        if distances(a[-1],b[0]) > distances(a[-1],b[-1]):
            b.reverse()
        plaza=Polygon(a+b)
        if not plaza.is_valid or plaza.area < 2.:
            raise ValueError(f"invalid forecourt: {entry['id']}")
        # Continue the existing south promenade. Its endpoint is owned by that
        # grammar; do not copy its northing into this one. Keep crossings legible.
        extended = plaza
        erase = []
        if ground_rules:
            if entry.get('join_existing_promenade'):
                from .landmarks import surface_details
                prev=ground_rules['landmark_detail']
                anchor,=selected(layers['places'],[prev['plaza_anchor']],local)
                lo=anchor.y+prev['promenade']['north_m'][1]
                x0,y0,x1,y1=plaza.bounds
                plaza=plaza.intersection(box(x0,lo,x1,y1))
                erase += [g for material,g,z in surface_details(layers,local,
                    ground_rules.get('landmark_detail'),plaza.envelope) if material=='paving-grey']
            for feat in layers['ways']:
                props = feat['properties']
                rule = ground_rules['ways'].get(props['kind'])
                if rule and rule['material']=='asphalt':
                    route=local(shape(feat['geometry']))
                    if route.intersects(plaza):
                        erase.append(route.buffer(rule['width_m']/2,cap_style=2))
            for name in ('buildings','waters','sports'):
                for feat in layers[name]:
                    obj=local(shape(feat['geometry']))
                    if obj.intersects(plaza):
                        erase.append(obj)
        if erase:
            plaza=plaza.difference(union_all(erase))
        pieces.append(('paving-grey',plaza,.135))
        pitch,width=entry['paving_pitch_m'],entry['seam_m']
        # Paver courses run perpendicular to the measured centreline.
        A,B=LineString(a),LineString(list(reversed(b)))
        length=(A.length+B.length)/2.
        for i in range(1,int(length/pitch)+1):
            t=i*pitch/length
            u,v=A.interpolate(t,normalized=True),B.interpolate(t,normalized=True)
            line=LineString([u,v]).buffer(width/2,cap_style=2).intersection(plaza)
            if not line.is_empty:
                pieces.append(('granite-grey',line,.15))
        for spec in entry['planting']:
            for key,bed in zip(spec['greens'],selected(layers['greens'],spec['greens'],local)):
                bed=bed.difference(extended)
                if 'max_distance_from_paving_m' in spec:
                    bed=bed.intersection(plaza.buffer(spec['max_distance_from_paving_m']))
                beds.append((entry['id']+'/'+key,bed,spec))
    return pieces,beds

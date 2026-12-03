"""3-D label anchors for authored, floor-located points. A floor locator is not a shop threshold."""
from shapely.geometry import shape
from ..map.place_levels import resolved_place_parents
from ..map.storey_levels import floor_index, storey_layout
from twinview_compile.building import CAP_M


def located_places(layers, records, masses, grammars, local, base_z=None):
    parents = resolved_place_parents(layers)
    out = []
    for f in sorted(layers['places'], key=lambda f: f['properties']['id']):
        p = f['properties']
        if 'parent' not in p or p.get('position_scope') == 'address':
            continue
        floor = parents[p['id']]
        bid, _, lev = floor.rpartition('/')
        if not bid or bid not in records:
            continue  # outdoor campus/area membership carries no building floor or altitude
        b = records[bid]['properties']
        n = floor_index(lev, b)
        if n is None or n < 1:  # a basement ID supplies no z or below-grade shell
            continue
        solid_tops = [t for _, base, t in masses.get(bid, []) if t-base >= CAP_M]
        top = max(solid_tops, default=float(b['height_m']))
        z = storey_layout(int(b['levels']), top, authored=b.get('storey_heights_m'),
                          profile=grammars.get(bid, {}).get('storeys'))[n - 1][0]
        if base_z is not None:
            z += base_z[bid]
        x, y = local(shape(f['geometry'])).coords[0]
        anchor = {'id': p['id'], 'floor': floor, 'position_m': [round(x, 3), round(y, 3), round(z, 3)]}
        if 'floor_sector' in p:
            anchor['floor_sector'] = p['floor_sector']
        out.append(anchor)
    return out

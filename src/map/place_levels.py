"""A 2-D point can identify a building. An observed floor is an additional, checked relation."""
from __future__ import annotations
from shapely.geometry import shape
from shapely.strtree import STRtree
from shapely.ops import transform

try:
    from .authored import WGS_TO_M
    from .storey_levels import floor_index
except ImportError:  # build_authored also supports direct script execution
    from authored import WGS_TO_M
    from storey_levels import floor_index


def contained(layers):
    buildings = [(f['properties']['id'], shape(f['geometry'])) for f in layers['buildings']]
    tree = STRtree([geom for _, geom in buildings])
    parents = {}
    for f in layers['places']:
        inside = tree.query(shape(f['geometry']), predicate='covered_by')
        if len(inside) == 1:
            parents[f['properties']['id']] = buildings[int(inside[0])][0]
    return parents


OUTDOOR_AREA_LAYERS = ('greens', 'waters', 'sports', 'surfaces')


def used_areas(layers):
    """Explicit outdoor parents reuse named author polygons; no synthetic region or building."""
    used = {f['properties'].get('parent') for f in layers['places']}
    return {f['properties']['id']: f for key in OUTDOOR_AREA_LAYERS for f in layers.get(key, ())
            if f['properties'].get('name') and f['properties']['id'] in used}


def resolved_place_parents(layers):
    """Resolve explicit floor or outdoor area relations without nearest-building guesses."""
    parents = contained(layers)
    by_id = {f['properties']['id']: f for f in layers['buildings']}
    shells = {bid: shape(f['geometry']) for bid, f in by_id.items()}
    campuses = {f['properties']['id']: f for f in layers.get('campuses', ())}
    outdoor = {key: shape(f['geometry']) for key, f in (campuses | used_areas(layers)).items()}
    precincts = {f['properties']['id']: f for f in layers['places'] if f['properties'].get('site_scope') == 'precinct'}
    for f in layers['places']:
        p = f['properties']
        scope = p.get('position_scope')
        address_only = scope == 'address'
        if 'site_scope' in p and (p.get('site_scope') != 'precinct' or p.get('parent') not in campuses):
            raise ValueError(f"{p['id']}: a precinct marker must directly belong to its campus")
        if 'position_scope' in p and scope not in ('address', 'precinct'):
            raise ValueError(f"{p['id']}: unknown position scope")
        if 'parent' not in p:
            if scope:
                raise ValueError(f"{p['id']}: a scoped position needs a declared parent")
            if 'floor_sector' in p:
                raise ValueError(f"{p['id']}: a floor sector needs an observed floor")
            continue
        declared = p['parent']
        if not isinstance(declared, str):
            raise ValueError(f"{p['id']}: expected an authored floor or outdoor area id")
        if scope == 'precinct':
            # A named multi-building site is represented by its marker, not a
            # fabricated enclosing polygon. A documented shop unit can belong
            # to that site without becoming a room in any of its member blocks.
            at = shape(f['geometry'])
            group = precincts.get(declared)
            campus_id = group['properties']['parent'] if group else None
            if (campus_id not in campuses or not p['id'].startswith(campus_id + '/') or
                    not declared.startswith(campus_id + '/') or not outdoor[campus_id].covers(at)
                    or any(shell.covers(at) for shell in shells.values()) or 'floor_sector' in p
                    or 'site_scope' in p):
                raise ValueError(f"{p['id']}: unknown or incompatible named precinct")
            parents[p['id']] = declared
            continue
        if declared in outdoor:
            at = shape(f['geometry'])
            campuses_here = [pid for pid, area in campuses.items() if shape(area['geometry']).covers(at)]
            if (address_only or p['id'] in parents or 'floor_sector' in p or len(campuses_here) != 1
                    or (declared != campuses_here[0] and not declared.startswith(campuses_here[0] + '/'))
                    or not outdoor[declared].covers(at)):
                raise ValueError(f"{p['id']}: outdoor parent does not cover the point in its campus")
            parents[p['id']] = declared
            continue
        bid, _, suffix = declared.rpartition('/')
        if bid not in by_id or floor_index(suffix, by_id[bid]['properties']) is None:
            raise ValueError(f"{p['id']}: unknown building floor")
        if address_only:
            # This is an independently documented postal/service relation, never a
            # nearest-building rule. The retained point is not an interior XY.
            at = shape(f['geometry'])
            here = [cid for cid in campuses if outdoor[cid].covers(at)]
            if (len(here) != 1 or not bid.startswith(here[0] + '/') or not p['id'].startswith(here[0] + '/')
                    or any(shell.covers(at) for shell in shells.values())
                    or transform(WGS_TO_M, shells[bid]).distance(transform(WGS_TO_M, at)) > 15.0):
                raise ValueError(f"{p['id']}: address marker is inconsistent with the named local building")
        elif bid != parents.get(p['id']):
            raise ValueError(f"{p['id']}: explicit floor is not in its uniquely containing building")
        if 'floor_sector' in p and p['floor_sector'] not in {'north', 'south', 'east', 'west'}:
            raise ValueError(f"{p['id']}: unknown floor sector")
        parents[p['id']] = declared
    return parents

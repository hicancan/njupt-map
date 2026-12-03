"""A 2-D point can identify a building. An observed floor is an additional, checked relation."""
from __future__ import annotations
from shapely.geometry import shape
from shapely.strtree import STRtree

try:
    from .storey_levels import floor_index
except ImportError:  # build_authored also supports direct script execution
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
    records = {f['properties']['id']: f['properties'] for f in layers['buildings']}
    campuses = {f['properties']['id']: f for f in layers.get('campuses', ())}
    outdoor = {key: shape(f['geometry']) for key, f in (campuses | used_areas(layers)).items()}
    for f in layers['places']:
        p = f['properties']
        if 'parent' not in p:
            if 'floor_sector' in p:
                raise ValueError(f"{p['id']}: a floor sector needs an observed floor")
            continue
        declared = p['parent']
        if not isinstance(declared, str):
            raise ValueError(f"{p['id']}: expected an authored floor or outdoor area id")
        if declared in outdoor:
            at = shape(f['geometry'])
            campuses_here = [pid for pid, area in campuses.items() if shape(area['geometry']).covers(at)]
            if (p['id'] in parents or 'floor_sector' in p or len(campuses_here) != 1
                    or (declared != campuses_here[0] and not declared.startswith(campuses_here[0] + '/'))
                    or not outdoor[declared].covers(at)):
                raise ValueError(f"{p['id']}: outdoor parent does not cover the point in its campus")
            parents[p['id']] = declared
            continue
        bid, _, suffix = declared.rpartition('/')
        if bid != parents.get(p['id']) or bid not in records or floor_index(suffix, records[bid]) is None:
            raise ValueError(f"{p['id']}: explicit floor is not in its uniquely containing building")
        if 'floor_sector' in p and p['floor_sector'] not in {'north', 'south', 'east', 'west'}:
            raise ValueError(f"{p['id']}: unknown floor sector")
        parents[p['id']] = declared
    return parents

"""Translate an explicitly authored threshold into graph/scene inputs.

The legacy graph also has inferred terminal nodes. Their existence says
nothing about a clear opening in a physical wall.
"""
from collections import defaultdict
from math import isfinite

from .storey_levels import floor_index


def _number(x, low, high):
    return type(x) in (int, float) and isfinite(x) and low <= x <= high


def opening(feature):
    """A point without opening dimensions is a graph/label only."""
    p = feature['properties']
    raw = p.get('opening')
    if 'opening' not in p:
        return None
    keys = {'width_m', 'height_m', 'leaves', 'closed'}
    if (not isinstance(raw, dict) or raw.keys() - keys
            or not _number(raw.get('width_m'), .49, 4.)
            or not _number(raw.get('height_m'), 1.8, 5.)
            or type(raw.get('leaves', 1)) is not int or raw.get('leaves', 1) not in (1, 2)
            or type(raw.get('closed', False)) is not bool):
        raise ValueError(f"{p['id']}: invalid authored opening dimensions or state")
    return raw


def room_access_points(features, rooms):
    """Preserve an explicit empty list for rooms whose every entrance is closed."""
    by_room = defaultdict(list)
    for f in features:
        p, g = f['properties'], f.get('geometry') or {}
        owner = p.get('parent')
        if (owner not in rooms or not p['id'].startswith(owner + '/door/')
                or g.get('type') != 'Point'):
            raise ValueError(f"{p['id']}: a room door must be a point with a canonical room parent")
        points = by_room[owner]
        desc = opening(f)
        if not desc or not desc.get('closed', False):
            points.append(g['coordinates'])
    return by_room


def scene_openings(layers):
    """Existing point authorship is shared; do not duplicate coordinates in a scene layer."""
    buildings = {f['properties']['id']: f['properties'] for f in layers['buildings']}
    rooms = {f['properties']['id']: f['properties']['parent'] for f in layers['rooms']}
    result = []
    for kind, records in [('room', layers['room_doors']), ('entrance', layers['entrances'])]:
        for f in records:
            desc = opening(f)
            if desc is None:
                continue
            p, g = f['properties'], f.get('geometry') or {}
            if g.get('type') != 'Point':
                raise ValueError(f"{p['id']}: opening requires its point geometry")
            if kind == 'room':
                owner, did = p['parent'], p['id']
                if owner not in rooms or not did.startswith(owner + '/door/'):
                    raise ValueError(f'{did}: invalid opening room')
                fid = rooms[owner]
                bid, _, label = fid.rpartition('/')
            else:
                owner, bid = p['id'], p['parent']
                level = p.get('level', 1)
                if type(level) is not int or not level:
                    raise ValueError(f'{owner}: invalid entrance level')
                label = str(level) if level > 0 else 'B' + str(-level)
                fid, did = bid + '/' + label, owner + '/door'
            level = floor_index(label, buildings[bid]) if bid in buildings else None
            if level is None:
                raise ValueError(f'{did}: unknown building/storey')
            # The compiler takes provenance tags; these identify an author
            # input, not a survey or permission to enter. No bindings required.
            props = dict(id=did, building=bid, floor=fid, level=level,
                         inferred=True, source={'position': 'author_point', 'width': 'author_dimension'},
                         **{kind: owner}, **desc)
            result.append({'type': 'Feature', 'geometry': g, 'properties': props})
    return sorted(result, key=lambda f: f['properties']['id'])

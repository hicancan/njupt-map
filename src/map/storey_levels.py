"""Stable floor identity. Below-ground floors need independent evidence and need not have geometry."""
from copy import deepcopy


def _count(value, *, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f'invalid floor count: {value!r}')
    return value


def floor_index(suffix, record):
    """Resolve the authored integer/Bn spelling inside the stated building; reject aliases and guesses."""
    above = _count(record['levels'], minimum=1)
    below = _count(record.get('basement_levels', 0))
    if not isinstance(suffix, str):
        return None
    basement = suffix.startswith('B')
    number = suffix[1:] if basement else suffix
    maximum = below if basement else above
    if (not number or len(number) > len(str(maximum)) or not number.isascii() or not number.isdecimal()
            or number.startswith('0')):
        return None
    n = int(number)
    return (-n if basement else n) if 1 <= n <= maximum else None


def derive_floors(buildings):
    floors = []
    for f in buildings:
        p = f['properties']
        bid = p['id']
        above, below = _count(p['levels'], minimum=1), _count(p.get('basement_levels', 0))
        outline = p.get('storey_outline')
        if outline not in (None, 'footprint'):
            raise ValueError(f'{bid}: unknown storey outline {outline!r}')
        for level in (*range(1, above + 1), *range(-1, -below - 1, -1)):
            suffix = str(level) if level > 0 else f'B{-level}'
            props = {'id': f'{bid}/{suffix}', 'kind':'floor',
                     'name': f'{level}层' if level > 0 else f'地下{-level}层',
                     'parent': bid, 'level': level}
            if level > 0 and outline == 'footprint':
                props['outline_hint'] = {'kind':'exterior_projection', 'geometry_ref':bid}
            floors.append({'type':'Feature', 'properties':props,
                           'geometry':deepcopy(f['geometry']) if level > 0 else None})
    return floors

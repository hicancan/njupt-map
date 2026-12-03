"""Stable floor identity. Below-ground floors need independent evidence and need not have geometry."""
from copy import deepcopy
import math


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


def storey_layout(levels, top, *, authored=None, profile=None):
    """Walking-surface offsets and storey spans in metres above the building seat."""
    if authored is not None:
        if (not isinstance(authored, list) or len(authored) != levels or
                any(type(h) not in (int, float) or not math.isfinite(h) or h <= 0 for h in authored)):
            raise ValueError('storey_heights_m must contain one positive finite span per storey')
        heights = authored
    else:
        profile = profile or {}
        if 'levels_m' in profile:
            heights = profile['levels_m']
        else:
            ground = profile.get('ground_m', top / levels)
            heights = [ground] + [(top - ground) / max(1, levels - 1)] * (levels - 1)
    result, z = [], 0.
    for span in heights:
        result.append((z, span))
        z += span
    return result


def derive_floors(buildings):
    floors = []
    for f in buildings:
        p = f['properties']
        bid = p['id']
        above, below = _count(p['levels'], minimum=1), _count(p.get('basement_levels', 0))
        if 'storey_heights_m' in p:
            if p['storey_heights_m'] is None:
                raise ValueError('storey_heights_m cannot be null')
            storey_layout(above, p['height_m'], authored=p['storey_heights_m'])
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

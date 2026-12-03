"""Compile reusable tonal levels from the authored material families."""
from copy import deepcopy

WALL_TONES = {-2: .90, -1: .95, 0: 1., 1: 1.035, 2: 1.07}


def _shade(hex_rgb, factor):
    return '#' + ''.join(f'{min(255, round(int(hex_rgb[i:i+2], 16)*factor)):02X}' for i in (1, 3, 5))


def wall_material(materials, material, tone):
    """Return a shared palette id; the base material and pack format are unchanged."""
    if type(tone) is not int or tone not in WALL_TONES:
        raise ValueError(f'wall_tone must be an integer from -2 to 2, not {tone!r}')
    if tone == 0:
        return material
    spec = materials[material]
    if spec.get('pattern', {}).get('kind') != 'tile':
        raise ValueError(f'wall_tone requires a tile-family material, not {material}')
    id_ = f'{material}~{tone:+d}'
    if id_ not in materials:
        factor = WALL_TONES[tone]
        variant = deepcopy(spec)
        variant['base_color'] = _shade(spec['base_color'], factor)
        if 'joint_color' in spec['pattern']:
            variant['pattern']['joint_color'] = _shade(spec['pattern']['joint_color'], factor)
        materials[id_] = variant
    return id_


def resolve_wall_tones(materials, grammars):
    """Create variant entries once, before mesh palette/material indexing."""
    return {
        id_: {**grammar, 'wall': wall_material(materials, grammar.get('wall', 'tile-white'), grammar.get('wall_tone', 0))}
        for id_, grammar in grammars.items()
    }

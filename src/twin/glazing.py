"""Partition an existing flat pane at its drawn mullions. No new opening or facade."""
from functools import lru_cache

from .mesh import Part
from .teaching_components import classroom_doorlight


@lru_cache(maxsize=64)
def door_spans(width, height, frame):
    params = {'w_m': width, 'h_m': height, 'frame_m': frame}
    points = classroom_doorlight(params)['glass'].positions
    # The two disconnected rectangular faces are emitted in door/strip order.
    return tuple((min(p[0] for p in points[i:i+6]), max(p[0] for p in points[i:i+6]), points[i][1])
                 for i in range(0, len(points), 6))


def pane_spans(generator, params):
    if generator == 'classroom_doorlight':
        return door_spans(params['w_m'], params['h_m'], params['frame_m'])
    if generator != 'window':
        return ()
    n, _ = params.get('mullions', (1, 1))
    w = params['w_m']
    return tuple((w*(i/n-.5), w*((i+1)/n-.5), .01) for i in range(n))


def partition_glass(generator, params, part):
    """Preserve the glazing surface, UVs, winding and AO on both sides of each split."""
    if generator == 'classroom_doorlight':
        return tuple(Part(part.material, part.positions[i:i+6], part.uvs[i:i+6], part.ao[i:i+6])
                     for i in range(0, len(part.positions), 6))
    if generator != 'window' or len(part.positions) != 6:
        raise ValueError('pane decomposition requires a single rectangular window')
    n, _ = params.get('mullions', (1, 1))
    def mix(a, b, f):
        if isinstance(a, (float, int)):
            return a + (b-a)*f
        return tuple(mix(u, v, f) for u, v in zip(a, b, strict=True))
    def corners(values, l, r):
        return (mix(values[1], values[0], r), mix(values[1], values[0], l),
                mix(values[2], values[5], l), mix(values[2], values[5], r))
    panes = []
    for i in range(n):
        l, r = i/n, (i+1)/n
        pane = Part(part.material)
        pane.quad(*corners(part.positions, l, r), *corners(part.uvs, l, r), corners(part.ao, l, r))
        panes.append(pane)
    return tuple(panes)

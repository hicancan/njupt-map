"""Project the authored exterior approach into the existing finished-ground overlay."""
from collections import defaultdict
import json

import numpy as np
from shapely.geometry import shape
from twinview_compile.entry_transitions import resolve

from src.map.authored import project_local

from .format import MISSING, SURFACES
from .grade_seams import DRY_FINISHES, envelope, neighbours


STEP = 3  # eighths of a metre per neighbouring column


def entrance_columns(root, staged, layers, origin, grid, fields, raw, frozen):
    """Tie literal step feet to the surrounding terrain, leaving the flight intact.

    The Luanti roof/soil planes keep their original datum. The staircase adapter
    supplies the already-compiled physical foot and cut, so the approach cannot
    quietly disagree with the actual boxes. Domain size comes from the mapped
    approach of the entry; a mapped apron can additionally repair the adjoining
    soft grade without making a new path or overwriting a world feature.
    """
    if not (staged / 'entry_steps.json').is_file():
        return {}
    layout = json.loads((root / 'map/terrain-grade.json').read_bytes())
    packed = json.loads((staged / 'entry_steps.json').read_bytes())
    registry = {f['properties']['id']: (f['properties']['building'],
                project_local(shape(f['geometry']), origin)) for f in layers['building_forms']}
    entries = resolve(layout['entry_transitions'], registry)
    aprons = {x['building']:x for x in layout.get('aprons',())}
    void = {(x,z) for x,z,*_ in packed['clearance']}
    legacy = fields['ground'].astype(np.int32)*8+4
    ideal = np.rint((raw+.5)*8).astype(np.int32)
    wet = fields['water'] != MISSING
    surface = fields['surf']
    support = fields['building'] == 0
    kinds = DRY_FINISHES | {'green','grass'}
    covers = np.isin(surface,[SURFACES.index(s) for s in kinds])
    result = {}

    def ix(point):
        return point[1]-grid.z0,point[0]-grid.x0

    def cells(mask):
        return {(int(i)+grid.x0,int(j)+grid.z0):0
                for j,i in zip(*np.nonzero(mask),strict=True)}

    for key, stamp in packed['sources'].items():
        t = entries[key]
        if t.kind != 'steps':
            continue
        near = t.frame.poly(t.toe-t.blend,t.left-t.blend,t.toe+t.blend,t.right+t.blend)
        accepted = near
        apron = aprons.get(t.owner)
        if apron and apron['blend_m']>t.blend:
            # Wide local shoulder around the authenticated foot, with a narrower
            # tie across the corresponding apron towards the path.
            mid=(t.left+t.right)/2
            half=apron['walk_width_m']/2+apron['verge_width_m']
            reach=apron['blend_m']+apron['verge_width_m']
            accepted=accepted.union(t.frame.poly(t.toe-reach,mid-half,t.toe,mid+half))
        available = cells(grid.mask(accepted) & ~wet & covers & support)
        protected = set(cells(grid.mask(t.area))) | void
        allowed = {q:0 for q in available if q not in protected and q not in frozen}
        core = cells(grid.mask(t.core))
        if not core or set(core)-allowed.keys():
            raise ValueError(f'{key}: authored stair foot is missing dry unoccupied support')
        foot = round(float(stamp['base_m'])*8)
        if abs(foot/8-float(stamp['base_m'])) > 1e-5:
            raise ValueError(f'{key}: exterior foot is not a stable finished-ground datum')
        lower = [(q,foot,q) for q in core]
        upper = lower.copy()
        for q in allowed:
            old = int(legacy[ix(q)])
            for n in neighbours(*q):
                if n in allowed or n in protected:
                    continue
                j,i=ix(n)
                if not (0<=j<grid.height and 0<=i<grid.width):
                    raise ValueError(f'{key}: exposed approach at packed edge')
                if wet[j,i] or not covers[j,i] or not support[j,i]:
                    # Do not solve shoreline, intentional steps or a closed
                    # building. None of these is a walkable neighbour here.
                    continue
                fixed = int(legacy[j,i])
                budget = max(STEP,abs(fixed-old))
                lower.append((q,fixed-budget,n))
                upper.append((q,fixed+budget,n))
        lo,l_src=envelope(allowed,lower,-1,STEP)
        hi,h_src=envelope(allowed,upper,1,STEP)
        chosen={}
        for q in allowed:
            l,h=lo.get(q,-100000),hi.get(q,100000)
            if l>h:
                raise ValueError(f'{key}: joining the authored foot would disturb anchors '
                                 f'{l_src[q]} and {h_src[q]} near {q}')
            x,z=q
            u=(x+.5)*t.frame.u[0]+(z+.5)*t.frame.u[1]
            v=(x+.5)*t.frame.v[0]+(z+.5)*t.frame.v[1]
            side=max(t.left-v,0.,v-t.right)
            d=max(abs(t.toe-u),side)
            mix=min(1.,d/t.blend)
            preferred=round(foot+(int(ideal[ix(q)])-foot)*mix)
            chosen[q]=min(h,max(l,preferred))
        for q,y in chosen.items():
            for n in neighbours(*q):
                if n in chosen and abs(y-chosen[n])>STEP:
                    raise ValueError(f'{key}: finished approach still has a discontinuity at {q}')
            if y == legacy[ix(q)]:
                continue
            j,i=ix(q)
            if q in result:
                raise ValueError(f'{key}: overlapping supported approaches at {q}')
            result[q]=[y,int(surface[j,i])]
    return result

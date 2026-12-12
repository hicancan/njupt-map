"""Project the authored exterior approach into the existing finished-ground overlay."""
import json

import numpy as np
from shapely.geometry import shape
from twinview_compile.entry_transitions import resolve

from src.map.authored import load_layers, project_local
from src.map.twin_paving import from_layers

from .format import MISSING, SURFACES
from .grade_mesh import reconstruct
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
        return {}, {}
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
    result, ramps = {}, {}
    # Reuse the already-partitioned, shared forecourt geometry. A routing
    # width names a witness, not the edges of a physical plaza.
    paving=None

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
            reach=apron['blend_m']+apron['verge_width_m']
            # The whole frontage and its verge ease towards the foot. Farther
            # out, follow contiguous real paving rather than carving a strip
            # from the width of a way.
            soft=t.frame.poly(t.toe-reach,t.left-t.blend,t.toe,t.right+t.blend)
            if paving is None:
                from .columns import LAYERS
                src=load_layers(root,names=LAYERS)
                local=lambda geom:project_local(geom,origin)
                area=local(shape(src['campuses'][0]['geometry']))
                paving=from_layers(root,src,local,area).footprint
            connected=paving.intersection(t.core.buffer(reach))
            accepted=accepted.union(soft).union(connected)
        else:
            connected=t.core
        available = cells(grid.mask(accepted) & ~wet & covers & support)
        protected = set(cells(grid.mask(t.area))) | void
        allowed = {q:0 for q in available if q not in protected and q not in frozen}
        core = cells(grid.mask(t.core))
        if not core or set(core)-allowed.keys():
            raise ValueError(f'{key}: authored stair foot is missing dry unoccupied support')
        foot = round(float(stamp['base_m'])*8)
        if abs(foot/8-float(stamp['base_m'])) > 1e-5:
            raise ValueError(f'{key}: exterior foot is not a stable finished-ground datum')
        paved = set(cells(grid.mask(connected)))
        def pitch(a,b):
            if a in paved and b in paved:
                projected = (b[0]-a[0])*t.frame.u[0]+(b[1]-a[1])*t.frame.u[1]
                if projected == 0:
                    return 1 # no abrupt sideways channels on one plaza
            return STEP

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
                budget = max(pitch(q,n),abs(fixed-old))
                lower.append((q,fixed-budget,n))
                upper.append((q,fixed+budget,n))
        lo,l_src=envelope(allowed,lower,-1,STEP,edge_cost=pitch)
        hi,h_src=envelope(allowed,upper,1,STEP,edge_cost=pitch)
        targets=[]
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
            targets.append((q,preferred,q))
        # A raw terrain sample can exceed a permitted cross slope. Project
        # the targets between their two cone hulls before clamping to the
        # surveyed/fixed boundaries, otherwise individual clamping could
        # recreate visible gullies inside one continuous paved surface.
        major,_=envelope(allowed,targets,-1,STEP,edge_cost=pitch)
        minor,_=envelope(allowed,targets,1,STEP,edge_cost=pitch)
        chosen={q:min(hi.get(q,100000),max(lo.get(q,-100000),
                    (major[q]+minor[q]+1)//2)) for q in allowed}
        def outside_height(q):
            j, i = ix(q)
            if (q not in protected and 0 <= j < grid.height and 0 <= i < grid.width
                    and not wet[j,i] and covers[j,i] and support[j,i]):
                return int(legacy[j,i])

        # Include unchanged cells within the apron. Otherwise the visible
        # terrace returns at each same-elevation island or ownership edge.
        patch = reconstruct(chosen, outside_height, core, STEP)
        for q,y in chosen.items():
            for n in neighbours(*q):
                if n in chosen and abs(y-chosen[n])>pitch(q,n):
                    raise ValueError(f'{key}: finished approach still has a discontinuity at {q}')
            j,i=ix(q)
            if q in result:
                raise ValueError(f'{key}: overlapping supported approaches at {q}')
            # The shared paving partition, not a route line or rectangular
            # crop, defines the stone plaza. Do not replace turf outside it.
            s = int(surface[j,i])
            if q in paved and SURFACES[s] in {"grass","path"}:
                s = SURFACES.index("paving")
            result[q]=[y,s]
        ramps.update(patch)
    return result, ramps

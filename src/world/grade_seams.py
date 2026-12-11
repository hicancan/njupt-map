"""Feasibility of constrained dry support with hard outside anchors.

This does not alter the v1 pack or propose moving an unknown curb. A 3/8m
constraint on the same dry class is certifiable only when all boundary point
intervals are compatible. The current geometry is copied for transparency.
"""
import argparse
from collections import Counter, defaultdict
import heapq
import json
from pathlib import Path

import numpy as np
from shapely import distance, points
from shapely.geometry import LineString, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.audit import read_columns
from src.world.columns import terrain
DRY_FINISHES = {"asphalt", "paving", "path", "concrete"}
from src.world.grid import Grid


def neighbours(x,z):
    return ((x-1,z),(x+1,z),(x,z-1),(x,z+1))


def envelope(cells, seeds, direction, step):
    """Min or max cone propagated in Manhattan length over same-class cells."""
    q, pending, causes = {}, [], {}
    for point,bound,outside in seeds:
        b=direction*bound
        if b<q.get(point, float('inf')):
            q[point]=b
            causes[point]=outside
            heapq.heappush(pending,(b,point))
    while pending:
        value,p=heapq.heappop(pending)
        if value!=q[p]:continue
        for other in neighbours(*p):
            if cells.get(other)!=cells[p]:continue
            d=value+(step(p,other) if callable(step) else step)
            if d<q.get(other,float('inf')):
                q[other]=d
                causes[other]=causes[p]
                heapq.heappush(pending,(d,other))
    return {p:direction*v for p,v in q.items()},causes


def solve_fields(head, fields, scope, step=3, cross_edge_lock=False, *, root=ROOT):
    L=load_layers(root,names=('campuses','terrain'))
    o=origin_of(L)
    grid=Grid(head['x0'],head['z0'],head['w'],head['h'])
    g=fields['ground']; allowed={head['surfaces'].index(v) for v in scope['surfaces']}
    if not set(scope['surfaces'])<=DRY_FINISHES: raise ValueError('scope contains protected surfaces')
    route=LineString(scope['route_xz']);radius=scope['outer_half_width_m']
    x0,z0,x1,z1=route.buffer(radius).bounds
    ix=np.flatnonzero((grid.xs>=x0)&(grid.xs<=x1));iz=np.flatnonzero((grid.zs>=z0)&(grid.zs<=z1))
    JJ,II=np.meshgrid(iz,ix,indexing='ij'); coords=points(grid.xs[II],grid.zs[JJ])
    keep=(distance(coords,route)<radius)&(fields['building'][JJ,II]==0)&(fields['water'][JJ,II]==-32768)&np.isin(fields['surf'][JJ,II],list(allowed))
    C={(int(i+grid.x0),int(j+grid.z0)):int(fields['surf'][j,i]) for j,i in zip(JJ[keep],II[keep],strict=True)}
    if not C:
        raise ValueError('no eligible constrained finished-grade columns')
    if any(not (grid.x0 < x < grid.x0+grid.width-1 and grid.z0 < z < grid.z0+grid.height-1)
           for x,z in C):
        raise ValueError('finished grade touches a raster edge without an outside anchor')
    idx=lambda p:(p[1]-grid.z0,p[0]-grid.x0)
    base=lambda p:int(g[idx(p)])*8+4
    def grid_kind(p):
        ji=idx(p)
        if fields['building'][ji] or fields['water'][ji]!=-32768:
            return -1
        return int(fields['surf'][ji])
    raw,_,_=terrain(L,grid,lambda f:project_local(shape(f['geometry']),o))
    ideal={p:int(round((raw[idx(p)]+.5)*8)) for p in C}
    upper, lower = [], []
    for p,k in C.items():
        for n in neighbours(*p):
            if n in C: continue
            if grid_kind(n)==k:
                budget=step
            elif cross_edge_lock:
                # No new vertical jump at a protected or differently classified
                # transition beyond either the inherited gap or the dry limit.
                budget=max(step,abs(base(p)-base(n)))
            else:
                continue
            upper.append((p,base(n)+budget,n));lower.append((p,base(n)-budget,n))
    hi,hsrc=envelope(C,upper,1,step)
    lo,lsrc=envelope(C,lower,-1,step)
    bad=[p for p in C if lo.get(p,-100000)>hi.get(p,100000)]
    def show(p):
        return dict(column=p,lower=lo[p]/8,upper=hi[p]/8,low_anchor=lsrc[p],high_anchor=hsrc[p],
                    low_anchor_top=base(lsrc[p])/8,high_anchor_top=base(hsrc[p])/8)
    summary=dict(scope_selected=len(C),step_m=step/8,anchor_count=len({s[-1] for s in upper}),
                 problematic_cells=len(bad),conflicts=[show(p) for p in bad[:8]],cross_edge_locked=cross_edge_lock)
    if bad:return summary,None
    top={p:min(hi.get(p,100000),max(lo.get(p,-100000),h)) for p,h in ideal.items()}
    valid=True;edges=defaultdict(list)
    for p,k in C.items():
        for n in neighbours(*p):
            if n in C and n<p:continue
            old=abs(base(p)-base(n)); new=abs(top[p]-top.get(n,base(n)))
            same = grid_kind(n)==k
            if (same and new>step) or (cross_edge_lock and not same and new>max(old,step)): valid=False
            label=('inside' if n in C else 'boundary')+'_'+('same_grade_family' if same else 'different_semantic')
            edges[label].append((old,new))
    summary.update(solution_valid=valid,altered_columns=sum(base(p)!=t for p,t in top.items()),
                   max_abs_change_from_interpolated_m=max(abs(top[p]-h) for p,h in ideal.items())/8,
                   edge_groups={k:dict(count=len(a),baseline_max_m=max(x for x,y in a)/8,
                                      candidate_max_m=max(y for x,y in a)/8,
                                      newly_gt3over8=sum(y>step and y>x for x,y in a))
                                for k,a in edges.items()})
    return summary, top if valid else None


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('base',type=Path);p.add_argument('scope',type=Path)
    a=p.parse_args();source=json.loads(a.scope.read_bytes())
    table=[]
    for size in (source['outer_half_width_m'],14,19,25,35):
        trial={**source,'outer_half_width_m':size}
        rows=[solve_fields(*read_columns(a.base,True),trial,cross_edge_lock=flag)[0] for flag in (False,True)]
        table.append({'radius_m':size,'checks':rows})
    print(json.dumps(table,indent=2))

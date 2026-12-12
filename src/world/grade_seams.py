"""Deterministic boundary envelopes for covered walking surfaces."""
import heapq
DRY_FINISHES = {"asphalt", "paving", "path", "concrete"}

def neighbours(x,z):
    return ((x-1,z),(x+1,z),(x,z-1),(x,z+1))


def envelope(cells, seeds, direction, step, *, edge_cost=None):
    """Min or max cone over same-class cells; optional tighter edge weights."""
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
            d=value+(edge_cost(p,other) if edge_cost else step)
            if d<q.get(other,float('inf')):
                q[other]=d
                causes[other]=causes[p]
                heapq.heappush(pending,(d,other))
    return {p:direction*v for p,v in q.items()},causes



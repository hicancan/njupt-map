"""Bay paths on rings. Opt-in grouping spans short survey chords, including the ring seam."""
from bisect import bisect_right
from math import atan2, cos, hypot, radians
from itertools import pairwise


class Run:
    def __init__(self, points):
        self.points = points
        self.arc = [0.]
        for a, b in pairwise(points):
            self.arc.append(self.arc[-1] + hypot(b[0]-a[0], b[1]-a[1]))
        self.length = self.arc[-1]
        self.closed = points[0] == points[-1]

    def pos(self, t):
        t = t % self.length if self.closed else min(self.length, max(0., t))
        i = min(len(self.points)-2, bisect_right(self.arc, t)-1)
        a, b = self.points[i:i+2]
        f = (t-self.arc[i])/(self.arc[i+1]-self.arc[i])
        return (a[0]+f*(b[0]-a[0]), a[1]+f*(b[1]-a[1]))

    def face(self, t, span):
        x, y = self.pos(t)
        a, b = self.pos(t-span/2), self.pos(t+span/2)
        dx, dy = b[0]-a[0], b[1]-a[1]
        n = hypot(dx,dy)
        if not n:
            raise ValueError("zero-length facade tangent")
        nx, ny = dy/n, -dx/n
        # Quantized map curves are tiny stairs. Put the flat bay at the outer
        # support plane over its actual span rather than burying half the glass.
        if len(self.points)>2:
            ends = [t-span*.5, t+span*.5]
            sample = [self.pos(s) for s in ends]
            sample += [p for s,p in zip(self.arc,self.points) if ends[0] <= s <= ends[1]]
            d = max([0.] + [(px-x)*nx+(py-y)*ny for px,py in sample])
            x += d*nx; y += d*ny
        return x, y, nx, ny, atan2(-nx,ny)


def paths(ring, max_chord=0.):
    pts = [ring[0]]
    pts.extend(p for p,q in zip(ring[1:],ring) if p != q)
    if len(pts)<3: return
    lens = [hypot(b[0]-a[0], b[1]-a[1]) for a,b in pairwise(pts)]
    n = len(lens)
    if not max_chord:
        yield from (Run([a,b]) for a,b in pairwise(pts))
        return
    long = [i for i,s in enumerate(lens) if s>max_chord]
    if not long:
        # A uniformly tessellated polygon can still have sharp corners. Compare
        # tangents over a few metres so map quantization stair-steps do not split arcs.
        ring_run = Run(pts)
        reach = min(max_chord, ring_run.length/12)
        scores=[]
        for i,t in enumerate(ring_run.arc[:-1]):
            a,b,c=ring_run.pos(t-reach), pts[i], ring_run.pos(t+reach)
            dx,dy=b[0]-a[0],b[1]-a[1]; ex,ey=c[0]-b[0],c[1]-b[1]
            scores.append((dx*ex+dy*ey)/max(1e-12,hypot(dx,dy)*hypot(ex,ey)))
        split=[i for i,s in enumerate(scores) if s<cos(radians(55)) and s<=scores[(i-1)%n] and s<scores[(i+1)%n]]
        if not split:
            yield ring_run; return
        for a,b in zip(split,split[1:]+split[:1]):
            yield Run([pts[j%n] for j in range(a,(b if b>a else b+n)+1)])
        return
    start=long[0]; acc=[]
    for j in range(start,start+n):
        i=j%n; a,b=pts[i:i+2]
        if lens[i]>max_chord:
            if acc: yield Run(acc); acc=[]
            yield Run([a,b])
        else:
            if not acc: acc=[a]
            acc.append(b)
    if acc: yield Run(acc)

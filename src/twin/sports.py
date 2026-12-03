"""Sports grounds. The surveyed turf or court parcel fixes position and axes;
marking, seating and equipment measurements are authored in local metres."""
from __future__ import annotations
import math
from dataclasses import dataclass

from shapely import affinity, union_all
from shapely.geometry import LineString, Point, Polygon, box, shape

from .building import Placement
from .ground import polygons
from .mesh import Part, flat

@dataclass(frozen=True)
class Frame:
    x: float
    y: float
    a: float

    def xy(self, u, v):
        c,s = math.cos(self.a),math.sin(self.a)
        return self.x+c*u-s*v,self.y+s*u+c*v

    def map(self, g):
        c,s = math.cos(self.a),math.sin(self.a)
        return affinity.affine_transform(g,[c,-s,s,c,self.x,self.y])

    def unmap(self, g):
        c,s = math.cos(self.a),math.sin(self.a)
        return affinity.affine_transform(g,[c,s,-s,c,-self.x*c-self.y*s,self.x*s-self.y*c])

    def shift(self,u,v,angle=0.):
        return Frame(*self.xy(u,v),self.a+angle)


def axes(g):
    p=list(g.minimum_rotated_rectangle.exterior.coords)
    edges=[(q[0]-a[0],q[1]-a[1]) for a,q in zip(p,p[1:])]
    dx,dy=max(edges,key=lambda a:math.hypot(*a))
    # For nearly N/S pitches +u points north. The sign is stable for court grids too.
    if (dy if abs(dy)>abs(dx) else dx)<0: dx,dy=-dx,-dy
    return Frame(g.centroid.x,g.centroid.y,math.atan2(dy,dx))


def line(points,w):
    return LineString(points).buffer(w/2,cap_style=2,join_style=2)


def ring(x,y,r,w):
    return Point(x,y).buffer(r,quad_segs=24).exterior.buffer(w/2,join_style=2)


def rect_lines(a,b,c,d,w):
    return box(a,b,c,d).exterior.buffer(w/2,join_style=2)


class Layout:
    def __init__(self):
        self.faces=[]; self.items=[]; self.stands=[]; self.public={}
    def face(self,fr,mat,g,z):
        self.faces.extend((mat,p,z) for p in polygons(fr.map(g)) if p.area>.004)
    def item(self,fr,id,u,v,z=0.,angle=0.,**params):
        self.items.append(Placement(id,params,*fr.xy(u,v),z,fr.a+angle))


def oval(run,r):
    return LineString([(-run/2,0),(run/2,0)]).buffer(r,quad_segs=23)


def arena(out,p,entry,obstacles):
    fr=axes(p); interior=fr.unmap(p)
    run=entry['straight_m']; radius=entry['radius_m']; n=entry['lanes']
    lane=entry['lane_m']; outer=oval(run,radius+n*lane)
    surroundings=fr.unmap(obstacles)
    base=outer.buffer(entry.get('apron_m',1.5)).difference(surroundings)
    safe=lambda g:g.intersection(base)
    out.face(fr,'sport-apron',base,.121)
    out.face(fr,'sport-track',safe(outer),.136)
    # The north turn has two grass training sectors separated by a red runway.
    # Surveyed turf/track axes are shared with the actual football markings.
    for outline in entry.get('training_sectors_m', []):
        out.face(fr,'sport-turf',safe(Polygon(outline)).difference(interior),.15)
    for u,v in entry.get('practice_goals_m', []):
        out.item(fr,'football-goal',u,v,.16,angle=0. if v<0 else math.pi,w_m=5.,h_m=2.)

    # The map polygon describes the outer turf, not the painted playing rectangle.
    out.face(fr,entry.get('turf','sport-turf'),interior,.149)
    L=entry['play_m'][0]; W=entry['play_m'][1]; a,b=L/2,W/2
    strokes=[rect_lines(-a,-b,a,b,.11),line([(0,-b),(0,b)],.11),ring(0,0,9.15,.11)]
    for sign in [-1,1]:
        for d,w in [(16.5,40.32),(5.5,18.32)]:
            end=sign*a; inner=sign*(a-d)
            strokes.append(line([(end,-w/2),(inner,-w/2),(inner,w/2),(end,w/2)],.11))
        spot=sign*(a-11.)
        strokes.append(Point(spot,0).buffer(.17))
        arc=ring(spot,0,9.15,.11)
        cut=box(-a,-b,a-16.5,b) if sign==1 else box(-a+16.5,-b,a,b)
        strokes.append(arc.intersection(cut))
        out.item(fr,'football-goal',sign*a,0,.16,angle=sign*math.pi/2)
    strokes.append(Point(0,0).buffer(.17))
    out.face(fr,'sport-chalk',union_all(strokes).intersection(interior),.183)
    u0,v0,u1,v1=interior.bounds; bands=entry.get('mowing_bands',0)
    for k in range(0,bands,2):
        step=(u1-u0)/bands
        out.face(fr,entry.get('stripe','sport-turf-band'),interior.intersection(box(u0+k*step,v0-1,u0+(k+1)*step,v1+1)),.167)
    if entry.get('lane_marks',True):
        markings=union_all([oval(run,radius+i*lane).exterior.buffer(.038) for i in range(n+1)])
        out.face(fr,'sport-lane',safe(markings).difference(interior),.155)
    for stand in entry.get('stands',[]):
        side=stand['side']; x=stand.get('along_m',0.);y=side*stand['front_m']
        sx=stand['module_m'];count=stand['bays']
        apron=box(x-sx*count/2,min(y,side*(radius+n*lane)),x+sx*count/2,max(y,side*(radius+n*lane)))
        out.face(fr,'sport-apron',apron.difference(surroundings),.122)
        # A separate canopy hangs above the central sections. The other long
        # side has open terraces, rather than a mirrored copy of the main stand.
        for i in range(count):
            u=x+sx*(i-(count-1)/2); yaw=0 if side==1 else math.pi
            orient=fr.shift(u,y,yaw); depth=stand['rows']*stand['tread_m']
            footprint=orient.map(box(-sx/2,0,sx/2,depth))
            if obstacles.intersection(footprint).area>1 or p.intersection(footprint).area>0:
                continue
            out.stands.append(footprint)
            out.item(orient,'bleacher-bay',0,0,.13,w_m=sx,rows=stand['rows'],
                     tread_m=stand['tread_m'],rise_m=stand['rise_m'],accent=i%3)
            if 'canopy_bays' in stand and i in stand['canopy_bays']:
                j=stand['canopy_bays'].index(i);k=len(stand['canopy_bays'])
                def arch(t): return round(stand['eave_m']+stand['arch_m']*(1-(2*t/k-1)**2),2)
                # Reversing an east-side module reverses its local along-axis too.
                ends=[arch(j),arch(j+1)] if side==1 else [arch(j+1),arch(j)]
                out.item(orient,'stand-canopy',0,0,.13,w_m=sx,d_m=depth,rim0_m=ends[0],rim1_m=ends[1],
                         front0_m=round(-1.8-4.5*(1-(2*j/k-1)**2),2),
                         front1_m=round(-1.8-4.5*(1-(2*(j+1)/k-1)**2),2))
    out.public[entry['surface']]={'type':'football','venue_area_m2':p.area,'playing_m':[L,W],
                                  'stands':len(entry.get('stands',[]))}


SIZES={'basketball':(28.,15.),'tennis':(23.77,10.97),'volleyball':(18.,9.),
       'handball':(40.,20.)}


def grids(p,sport,fr,padding):
    """Fit complete courts only; compare both axes and grid phases on a concave site."""
    length,width=SIZES[sport]; candidates=[]
    for rot in [0,math.pi/2]:
        frame=fr.shift(0,0,rot); land=frame.unmap(p)
        minx,miny,maxx,maxy=land.bounds
        dx,dy=length+padding[0],width+padding[1]
        # Respect the mapped boundary when a handball parcel is slightly under 20 m:
        # the paint is clipped at its outer edge only, never inside another plot.
        if sport=='handball':
            if maxx-minx>=length-.4 and maxy-miny>=width-.6:
                return [(frame.shift((minx+maxx)/2,(miny+maxy)/2),length,min(width,maxy-miny-.22))]
            continue
        nx=min(24,int((maxx-minx+padding[0])/dx)); ny=min(24,int((maxy-miny+padding[1])/dy))
        if min(nx,ny)<1: continue
        for px in [.1,.5,.9]:
            for py in [.1,.5,.9]:
                x0=minx+length/2+(maxx-minx-length-(nx-1)*dx)*px
                y0=miny+width/2+(maxy-miny-width-(ny-1)*dy)*py
                selected=[]
                for i in range(nx):
                    for j in range(ny):
                        x,y=x0+i*dx,y0+j*dy
                        if land.covers(box(x-length/2-.12,y-width/2-.12,x+length/2+.12,y+width/2+.12)):
                            selected.append((frame.shift(x,y),length,width))
                candidates.append((len(selected),-abs(px-.5)-abs(py-.5),rot==0,selected))
    return max(candidates,key=lambda q:q[:3])[-1] if candidates else []


def court(out,fr,typ,L,W,zone):
    a,b=L/2,W/2; w=.09
    paint=[rect_lines(-a,-b,a,b,w),line([(0,-b),(0,b)],w)]
    if typ=='basketball':
        paint.append(ring(0,0,1.8,w))
        for s in [-1,1]:
            end=s*a; free=s*(a-5.8);basket=s*(a-1.575)
            paint.append(line([(end,-2.45),(free,-2.45),(free,2.45),(end,2.45)],w))
            paint.append(ring(free,0,1.8,w))
            # Three-point side lines join the circular arc at an actual intersection.
            y=b-.9; d=math.sqrt(max(0,6.75**2-y**2)); cut=s*(a-1.575-d)
            part=ring(basket,0,6.75,w)
            clip=box(-a,-b,cut,b) if s==1 else box(cut,-b,a,b)
            paint+=[part.intersection(clip),line([(end,y),(cut,y)],w),line([(end,-y),(cut,-y)],w)]
            out.item(fr,'basket-goal',s*(a+1.0),0,.16,angle=s*math.pi/2)
    elif typ=='tennis':
        paint += [line([(-a,y),(a,y)],w) for y in [-4.115,4.115]]
        paint += [line([(x,-4.115),(x,4.115)],w) for x in [-6.4,6.4]]
        paint.append(line([(-6.4,0),(6.4,0)],w))
        out.item(fr,'court-net',0,0,.16,w_m=12.8,h_m=1.)
    elif typ=='volleyball':
        paint += [line([(x,-b),(x,b)],w) for x in [-3.,3.]]
        out.item(fr,'court-net',0,0,.16,w_m=W+1.,h_m=2.4)
    elif typ=='handball':
        for s in [-1,1]:
            end=s*a; edge=LineString([(end,-1.5),(end,1.5)]).buffer(6,quad_segs=16)
            paint.append(edge.exterior.buffer(w/2).intersection(box(-a,-b,a,b)))
            paint.append(line([(s*(a-7),-.5),(s*(a-7),.5)],w))
            out.item(fr,'football-goal',end,0,.16,angle=s*math.pi/2,w_m=3.,h_m=2.)
    out.face(fr,'sport-chalk',union_all(paint).intersection(fr.unmap(zone)),.168)


def layout(layers,local,rules,settings):
    out=Layout();src={f['properties']['id']:local(shape(f['geometry'])) for f in layers['sports']}
    # Do not extend tracks, seating or props into mapped roads, water or buildings.
    obstacles=[local(shape(f['geometry'])) for layer in ('waters','buildings') for f in layers[layer]]
    for f in layers['ways']:
        kind=f['properties']['kind']
        spec=rules['ways'].get(kind)
        if spec and kind not in ('curated_path','footway','path','pedestrian','steps','track'):
            obstacles.append(local(shape(f['geometry'])).buffer(spec['width_m']/2))
    fixed=union_all(obstacles)
    for entry in settings:
        p=src[entry['surface']]
        other=[src[v['surface']] for v in settings if v is not entry]
        near=union_all([fixed.intersection(p.buffer(74)),*[q for q in other if q.distance(p)<70]])
        if entry['type']=='football':
            arena(out,p,entry,near);continue
        fr=axes(p); typ=entry['type'];zone=p.difference(near)
        out.face(fr,entry['material'],fr.unmap(zone),.123)
        play=zone
        if 'play_along' in entry:
            left,_,right,_=fr.unmap(p).bounds; start,end=entry['play_along']
            play=zone.intersection(fr.map(box(left+(right-left)*start,-120,left+(right-left)*end,120)))
        slots=grids(play,typ,fr,entry['padding_m'])
        for sf,L,W in slots:
            out.face(sf,'sport-court-fill',box(-L/2,-W/2,L/2,W/2).intersection(sf.unmap(zone)),.14)
            court(out,sf,typ,L,W,zone)
        # Pitched segments, a pedestrian opening on the two long sides,
        # a light mast on alternate sides. Provision rather than a pole census.
        area=p.buffer(-.28,join_style=2)
        for a,b in zip(area.exterior.coords,list(area.exterior.coords)[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
            if length<7.:continue
            n=int(length/4.); seg=length/n; ang=math.atan2(dy,dx)
            for i in range(n):
                frac=(i+.5)/n; px,py=a[0]+frac*dx,a[1]+frac*dy
                if n>=5 and i==n//2:continue
                segment=LineString([(a[0]+i/n*dx,a[1]+i/n*dy),(a[0]+(i+1)/n*dx,a[1]+(i+1)/n*dy)])
                if near.distance(segment)<.25:continue
                f=Frame(px,py,ang)
                out.item(f,'court-fence',0,0,.12,w_m=round(seg*20)/20,h_m=entry['fence_m'])
            if length>30.:
                for i in range(max(1,int(length/35))):
                    t=(i+.5)/max(1,int(length/35));x=a[0]+t*dx;y=a[1]+t*dy
                    pt=Point(x,y)
                    if near.distance(pt)>1.5:
                        f=Frame(x,y,ang)
                        out.item(f,'court-light',0,0,.13)
        out.public[entry['surface']]={'type':typ,'courts':len(slots)}
    return out


def tiled_faces(faces,cell_m,terrain=None):
    """Keep all fine field markings in local chunks; never bloat the first-frame pack."""
    by_cell={}
    for material,p,z in faces:
        if p.is_empty:continue
        x,y,X,Y=p.bounds
        for i in range(math.floor(x/cell_m),math.floor(X/cell_m)+1):
            for j in range(math.floor(y/cell_m),math.floor(Y/cell_m)+1):
                lo,bo=i*cell_m,j*cell_m
                for piece in polygons(p.intersection(box(lo,bo,lo+cell_m,bo+cell_m)),.0001):
                    if piece.area<.0001:continue
                    parts=by_cell.setdefault((i,j),{})
                    part = parts.setdefault(material,Part(material))
                    if terrain is None:
                        flat(part,piece,z)
                    else:
                        terrain.drape(part,piece,z)
    return {cell:{m:p for m,p in parts.items() if len(p)} for cell,parts in by_cell.items()}

"""Hall shells follow mapped forms. Recesses are actual openings with deep soffits.
Only the simple profiles are in the grammar; no photographed surfaces are sampled."""
from __future__ import annotations
import math

from shapely.geometry import Polygon, LineString, Point, box as rect
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from . import lettering
from .mesh import Part, flat, walls
from .sports import Frame
from .sports_components import line3


def xy_frame(a,b):
    return Frame(*a,math.atan2(b[1]-a[1],b[0]-a[0]))


def quad(part,corners):
    a,b,c,d=corners
    part.quad(a,b,c,d,(0,0),(math.dist(a,b),0),(math.dist(c,d),math.dist(b,c)),(0,math.dist(a,d)))


def transfer(out,fr,parts):
    for mat,src in parts.items():
        dst=out.part(mat);dst.positions.extend((*fr.xy(x,y),z) for x,y,z in src.positions)
        dst.uvs.extend(src.uvs);dst.ao.extend(src.ao)


class Group(dict):
    def __missing__(self,key):
        self[key]=Part(key)
        return self[key]


def lamina(part,fr,poly,offset=0.):
    """Triangulate a wall in (along,elevation), then stand it vertically."""
    raw=Part('')
    flat(raw,poly,0)
    part.positions.extend((*fr.xy(s,offset),z) for s,z,_ in raw.positions)
    part.uvs.extend(raw.uvs);part.ao.extend(raw.ao)


def prism(part,p,z,h):
    if p.is_empty or h<=z:return
    for g in getattr(p,'geoms',[p]):
        if g.geom_type=='Polygon' and g.area>.003:
            walls(part,g,z,h,occlude_foot=z<.01);flat(part,g,h)


def face_panels(parts,edge,L,h,panels,material):
    """Hole tuple is (outer polygon, inner polygon, depth, material, mullion spacing, fin).
    The inward edge of a deep bevel meets its pane; horizontal ribbons are shallow."""
    outer=rect(0,0,L,h)
    holes=[p[0] for p in panels]
    body=outer.difference(unary_union(holes))
    if not body.is_empty:
        for g in getattr(body,'geoms',[body]):
            if g.geom_type=='Polygon':lamina(parts[material],edge,g)
    for shell,inner,t,glass,grid,fin in panels:
        s0=list(shell.exterior.coords); s1=list(inner.exterior.coords)
        assert len(s0)==len(s1)
        for (a,b),(c,d) in zip(zip(s0,s0[1:]),zip(s1,s1[1:])):
            quad(parts[material],[(*edge.xy(a[0],0),a[1]),(*edge.xy(b[0],0),b[1]),
                                  (*edge.xy(d[0],t),d[1]),(*edge.xy(c[0],t),c[1])])
        if glass is None:continue
        lamina(parts[glass],edge,inner,t+.002)
        lo,bo,hi,to=inner.bounds
        if grid:
            ns=max(1,round((hi-lo)/grid[0]));nz=max(1,round((to-bo)/grid[1]))
            for u in [lo+i*(hi-lo)/ns for i in range(1,ns)]:
                strip=inner.intersection(rect(u-.055,bo-.1,u+.055,to+.1))
                if strip.geom_type=='Polygon' and strip.area>0:lamina(parts['alu-grey'],edge,strip,t-.04)
            for z in [bo+i*(to-bo)/nz for i in range(1,nz)]:
                strip=inner.intersection(rect(lo-.1,z-.065,hi+.1,z+.065))
                if strip.geom_type=='Polygon' and strip.area>0:lamina(parts['alu-grey'],edge,strip,t-.04)
        if fin:
            n=max(2,round((hi-lo)/fin))
            for i in range(n):
                u=lo+(i+.5)*(hi-lo)/n
                # Blades sit in front of the glazing and do not float over the outer face.
                q=rect(u-.11,bo,u+.11,to).intersection(inner)
                if q.geom_type=='Polygon' and q.area:
                    lamina(parts['tile-white'],edge,q,t-.34)


def sq(x,z,X,Z,d=.2,glass='glass-dark',grid=(2.2,1.3),fin=0):
    p=rect(x,z,X,Z)
    return p,p,d,glass,grid,fin


def bevel(x0,z0,x1,z1,shift,depth):
    dx=min((x1-x0)*.1,.5);dz=min((z1-z0)*.12,.55)
    shell=Polygon([(x0,z0),(x1,z0),(x1+shift,z1),(x0+shift,z1)])
    inner=Polygon([(x0+dx,z0+dz),(x1-dx,z0+dz),(x1+shift-dx,z1-dz),(x0+shift+dx,z1-dz)])
    return shell,inner,depth,'glass-dark',(2.0,2.1),0


def roof(parts,p,h,mat,edge_mat,rise=.7,seam_gap=1.65):
    """Shallow pair of pitched sheets separated by a ridge; rim encloses, not covers, the roof."""
    # Regular crenellations are clipped against the as-authored perimeter.
    p=p.simplify(.18,preserve_topology=True); rim=1.3 if mat=='sport-roof-blue' else .7
    inner=p.buffer(-rim,join_style=2)
    if inner.is_empty:return
    prism(parts[edge_mat],p.difference(inner),h-.25,h+.25)
    minx,miny,maxx,maxy=inner.bounds;center=(miny+maxy)/2; half=(maxy-miny)/2
    zr=lambda y:h-.16+rise*(1-abs(y-center)/half)
    for k in [rect(minx-2,miny-2,maxx+2,center),rect(minx-2,center,maxx+2,maxy+2)]:
        for zone in getattr(q:=inner.intersection(k),'geoms',[q]):
            if zone.geom_type!='Polygon' or zone.is_empty:continue
            raw=Part(mat);flat(raw,zone,0)
            qpart=parts[mat];qpart.positions.extend((x,y,zr(y)) for x,y,_ in raw.positions)
            qpart.uvs.extend(raw.uvs);qpart.ao.extend(raw.ao)
    # Every fourth standing-seam group remains legible on the campus-scale medium LOD.
    for i in range(1,math.ceil((maxx-minx)/seam_gap)):
        x=minx+i*seam_gap
        for a,b in [(miny-1,center),(center,maxy+1)]:
            cut=LineString([(x,a),(x,b)]).intersection(inner)
            for seg in getattr(cut,'geoms',[cut]):
                if seg.geom_type=='LineString' and seg.length>.2:
                    (u,v),(U,V)=seg.coords[0],seg.coords[-1]
                    line3(parts[mat],(u,v,zr(v)+.035),(U,V,zr(V)+.035),.045,sides=4)


def new_hall(out,pr,masses,index):
    major=[]
    for key in [pr['large_form'],pr['small_form']]:
        if key not in index or len(index[key])!=1:raise ValueError(f'{out.id}: invalid roof form {key}')
        major.append(index[key][0])
    all_geo=unary_union([g for g,b,t in masses if b==0]);center=all_geo.centroid
    fr=Frame(center.x,center.y,math.radians(pr['axis_deg']));parts=Group()
    tops={g.wkb:t for g,b,t in major}
    for block in getattr(all_geo,'geoms',[all_geo]):
        for ring in block.interiors:
            court=fr.unmap(Polygon(ring))
            if court.area>40:flat(parts['paving-grey'],court,.128)

    # The narrow bridges bound the opening; planar caps flagged in the map must not
    # be re-expanded into full-storey prisms. Keep all genuinely distinct masses.
    for g,b,t in masses:
        if b>0 or g.wkb in tops:continue
        p=fr.unmap(g).simplify(.14)
        # The two strips of small map extrusions along the main hall are facade
        # relief samples, not separate towers. The continuous splayed shell
        # below supplies their relief and the open entrance instead.
        if 15<t<18 and abs(p.centroid.y)>31 and p.area<65:continue
        prism(parts['tile-warm-grey'],p,b,t)
        flat(parts['roof-membrane'],p,t+.025)
    # Low connectors have mechanical decks, but leave the void to open sky.
    # These are repeated rooftop units, not an inventory of actual equipment.
    for g,b,h in masses:
        if b>0 or g.wkb in tops:continue
        deck=fr.unmap(g).buffer(-1.15,join_style=2)
        if deck.is_empty:continue
        x0,y0,x1,y1=deck.bounds
        if x1-x0<6 or y1-y0<3:continue
        for i in range(min(5,int((x1-x0)/4))):
            x=x0+1.8+i*3.4;y=(y0+y1)/2
            body=rect(x-.7,y-.6,x+.7,y+.6)
            if not deck.covers(body):continue
            prism(parts['paint-grey'],body,h+.04,h+.68)
            prism(parts['paint-navy'],rect(x-.51,y-.41,x+.51,y+.41),h+.68,h+.72)
    for idx,(g,b,h) in enumerate(major):
        p=orient(fr.unmap(g).simplify(1.0,preserve_topology=True),1)
        R=list(p.exterior.coords)
        for a,b in zip(R,R[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1]; L=math.hypot(dx,dy);edge=xy_frame(a,b);panels=[]
            if L>19:
                lo,hi=1.65,L-1.65
                if idx==0 and abs(dx)>abs(dy) and (a[1]+b[1])/2>0:
                    # Stadium-side shell: narrow clerestory, long recessed glazing,
                    # low splayed windows, and one wide portal. The portal soffit,
                    # side returns and public stair frame an opening, not a pane.
                    panels.append(sq(lo,h-2.50,hi,h-1.83,.28,'glass-blue',(2.5,2.)))
                    panels.append(sq(lo+1.1,h*.52,L*.61,h*.71,.76,'glass-dark',(2.8,1.3)))
                    for j in range(5):
                        start=L*(.07+j*.108)
                        panels.append(bevel(start,2.15,start+L*.068,7.4,1.35,1.4))
                    shell=Polygon([(L*.627,0),(L*.972,0),(L*.92,h*.731),(L*.687,h*.731)])
                    inner=Polygon([(L*.639,.04),(L*.961,.04),(L*.906,h*.683),(L*.696,h*.683)])
                    panels.append((shell,inner,5.8,None,None,0))
                    for j in range(9):
                        st=rect(L*.70,1.0+j*.42,L*.91,1.0+(j+1)*.42)
                        prism(parts['concrete-light'],edge.map(st),0,.18*(j+1))
                    face_panels(parts,edge,L,h,panels,'tile-warm-grey')
                    continue
                panels += [sq(lo,.85,hi,3.25,.5),sq(lo,5.0,hi,6.05,.55)]
                if idx==0 and abs(dx)>abs(dy):
                    # The stand-side elevation has a row of deep splayed punched bays.
                    count=max(3,round((L-7)/7.1));bay=(L-7)/count
                    panels += [bevel(3.5+j*bay,9.7,3.5+(j+.69)*bay,h-2.5,.7,1.48) for j in range(count)]
                elif idx==0 and (a[0]+b[0])/2<p.centroid.x:
                    shell=Polygon([(2.4,8),(L-2.4,8),(L-1.55,h-1.45),(1.55,h-1.45)])
                    inner=Polygon([(3.3,8.9),(L-3.3,8.9),(L-3,h-2.5),(3.0,h-2.5)])
                    panels.append((shell,inner,1.25,'glass-dark',(2.1,2.),1.35))
                    # A lower projecting entrance canopy with a narrow stepped front fascia.
                    cap=rect(L*.15,-2.0,L*.85,.12)
                    prism(parts['tile-warm-grey'],edge.map(cap),3.65,4.65)
                    for z in (3.92,4.20,4.48):
                        prism(parts['paint-grey'],edge.map(rect(L*.15,-2.08,L*.85,-2)),z,z+.055)
                else:
                    panels += [sq(lo,9.4,hi,h-2.6,.65,'glass-blue',(2.65,1.7))]
            face_panels(parts,edge,L,h,panels,'tile-warm-grey')
        for hole in p.interiors:walls(parts['tile-warm-grey'],Polygon(hole),0,h,inward=True)
        roof(parts,p,h,'sport-roof-alloy','concrete-light',.95 if idx==0 else .5)
    transfer(out,fr,parts)


def old_hall(out,pr,masses,signs=None):
    g,base,H=max(masses,key=lambda m:m[2]-m[1]);center=g.centroid
    fr=Frame(center.x,center.y,math.radians(pr['axis_deg']));p=fr.unmap(g).simplify(.24)
    x0,y0,x1,y1=p.bounds;s=y0+(y1-y0)*pr['main_fraction']
    main=p.intersection(rect(x0-1,y0-1,x1+1,s));other=p.difference(main);parts=Group()
    for geom,h,is_main in [(main,H,True),(other,H*pr['annex_height_ratio'],False)]:
        for shell in getattr(geom,'geoms',[geom]):
            if shell.geom_type!='Polygon' or shell.area<3:continue
            R=list(orient(shell,1).exterior.coords)
            for a,b in zip(R,R[1:]):
                edge=xy_frame(a,b);L=math.dist(a,b);panels=[]
                if L>14:
                    if is_main and a[1]+b[1]<2*(y0+2):
                        n=7; step=(L-2.4)/n
                        for j in range(n):
                            u=1.2+j*step;e=u+step-1.0
                            panels += [sq(u,1.0,e,3.7,.32,'glass-dark'),
                                       sq(u,.8*H-4.4 if j<6 else 4.,e,.84*H,.28,'glass-blue',(1.1,1.2))]
                            panels.append(sq(u,.90*H,e,.97*H,.36,'glass-dark',(3.,3.)))
                    elif not is_main or (a[0]+b[0])>2*(x1-3):
                        for j in range(3):
                            z=2.1+j*(h-4)/3
                            panels.append(sq(1.2,z,L-1.2,z+.86,.24))
                face_panels(parts,edge,L,h,panels,'tile-white')
                if is_main and L>16 and (a[0]+b[0])/2<x0+2. and abs(a[1]-b[1])>L*.9:
                    if spec := pr.get('west_sign'):
                        name = lettering.get(signs or {}, spec['sign'])
                        along, bottom = L*spec['along'], h*spec['base_fraction']
                        if not name.width_m/2 < along < L-name.width_m/2 or bottom+name.height_m > h:
                            raise ValueError(f'{out.id}: west sign does not fit beside the rings')
                        lettering.write(parts[name.material], name, edge.xy(along,-.06),
                                        (math.cos(edge.a),math.sin(edge.a)), bottom)
                    # The west end faces the new hall. Five open rings sit above a low
                    # projecting entry screen; neither occupies the long glazed side.
                    r=min(1.62,L*.044);cx=L*.5;cz=h*.65
                    for du,dz,mat in [(-2.16,0,'sport-roof-blue'),(0,0,'paint-navy'),
                          (2.16,0,'lacquer-vermilion'),(-1.08,-.92,'foliage-autumn-gold'),
                          (1.08,-.92,'sport-court-fill')]:
                        ann=Point(cx+du*r,cz+dz*r).buffer(r,quad_segs=14).difference(
                            Point(cx+du*r,cz+dz*r).buffer(r*.79,quad_segs=14))
                        lamina(parts[mat],edge,ann,-.1)
                    w=min(L*.18,7.0)
                    front=[(cx-w+2*w*j/14,-1.62-.44*math.sin(2*math.pi*j/14)) for j in range(15)]
                    screen=LineString(front).buffer(.16,cap_style=2)
                    prism(parts['tile-white'],edge.map(screen),2.65,3.02)
                    for x,y in front[::7]:
                        prism(parts['tile-white'],edge.map(rect(x-.15,y-.15,x+.15,y+.15)),0,2.8)
            if is_main:roof(parts,shell,h,'sport-roof-blue','stone-dark-grey',.75,1.5)
            else:flat(parts['roof-membrane'],shell,h+.01)
    transfer(out,fr,parts)

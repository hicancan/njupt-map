"""Exterior-only residence shells; a shared profile and mapped masses, never an interior plan."""
from itertools import pairwise
from math import atan2, floor, hypot
from shapely import union_all
from shapely.geometry import Point, Polygon
from .mesh import Part, box, flat, rings, walls
from .residence_detail import (bay_centres, cladded_wall, courtyard_frame, detail_for,
                               edge_box, solar_rows)


def resolve(grammars, profiles):
    return {bid: ({**g, 'wall': profiles[g['residence_profile']]['wall'],
                   'roof': {'material':g.get('roof_finish', profiles[g['residence_profile']]['roof_material'])},
                   'residence': profiles[g['residence_profile']]} if 'residence_profile' in g else g)
            for bid, g in grammars.items()}


def polygons(geom):
    if geom.is_empty:
        return
    if geom.geom_type == 'Polygon':
        yield geom
    elif hasattr(geom, 'geoms'):
        for g in geom.geoms:
            yield from polygons(g)


def shells(masses):
    # Pixel-gridded mass traces otherwise break a long architectural face into
    # one-metre pieces. Keep the measured step heights and large articulated offsets.
    solids = [(p.simplify(1.05, preserve_topology=True), b, t) for p,b,t in masses if t>b+.001]
    levels = sorted({z for _,b,t in solids for z in (b,t)})
    return [(b,t,union_all([p for p,lo,hi in solids if lo<=(b+t)/2<hi]))
            for b,t in pairwise(levels)]


def frontage(plan):
    # Long wall normal, signed toward the more sunward facade, independent
    # of the direction of the source ring; shared fallback, not a room survey.
    edges=list(pairwise(plan.minimum_rotated_rectangle.exterior.coords))
    a,b=max(edges,key=lambda ab:(ab[1][0]-ab[0][0])**2+(ab[1][1]-ab[0][1])**2)
    dx,dy=b[0]-a[0], b[1]-a[1]
    d=hypot(dx,dy); nx,ny=dy/d,-dx/d
    return (-nx,-ny) if ny>.05 or (abs(ny)<=.05 and nx<0) else (nx,ny)


def balcony(p):
    """One metric bay: rear glazing, projecting deck, perforated rail, empty drying bar."""
    shell,metal,glass=Part('shell'),Part('metal'),Part('glass')
    w,d,h=p['w_m'],p['depth_m'],p['h_m']; a=w/2
    frame=p['frame']; inset=p.get('recessed',False)
    box(shell,-a,-.025,0,a,d,.16,bottom=True)
    # A half-height masonry apron leaves the rail and dark recess visible overhead.
    open_rail=p.get('open_rail',False)
    parapet=.2 if inset or open_rail else .47 if frame else .69
    box(shell,-a,d-.13,.16,a,d,parapet)
    if frame:
        for x in (-a,a-.16):
            box(shell,x,.075,.16,x+.16,d,h,bottom=True)
        box(shell,-a,.05,h-.13,a,d,h,bottom=True)
    else:
        for x in (-a,a-.10):
            box(shell,x,.045,.16,x+.10,d,.93,bottom=True)
    for x in (-a+.075,0.,a-.075):
        box(metal,x-.025,d-.095,parapet,x+.025,d-.04,1.04)
    box(metal,-a,d-.10,1.00,a,d-.035,1.06)
    if inset or open_rail:
        for z in (.42,.62,.83):
            box(metal,-a,d-.105,z,a,d-.052,z+.043)
    if p['drying']:
        box(metal,-a+.15,d-.37,h-.38,a-.15,d-.33,h-.34)
        for x in (-a+.15,a-.19):
            box(metal,x,.035,h-.39,x+.04,d-.32,h-.33)
    # Back glazing is fixed to the wall, not pasted on the outer balcony rail.
    x0,x1=-a+.27,a-.34
    glass.quad((x1,.048,.24),(x0,.048,.24),(x0,.048,h-.32),(x1,.048,h-.32),
               (x1,.24),(x0,.24),(x0,h-.32),(x1,h-.32),(.62,.62,.8,.8))
    for x in (x0,(x1+x0)/2,x1):
        box(metal,x-.032,.04,.23,x+.032,.092,h-.30)
    if inset:
        for part in (shell,metal,glass):
            part.positions=[(x,y-d+.02,z) for x,y,z in part.positions]
    return {'shell':shell,'metal':metal,'glass':glass}


def build(grammar, record, masses):
    from .building import Built, Placement
    out=Built(grammar['id']); profile=grammar['residence']; kind=grammar['residence_profile']
    bands=[s for s in shells(masses) if not s[2].is_empty]
    poly0=max(polygons(bands[0][2]),key=lambda g:g.area)
    fnx,fny=frontage(poly0); wall=grammar['wall']
    # Main parapet elevation excludes small mapped rooftop blocks; branches
    # that rise above it retain their real form heights underneath their caps.
    main_area=bands[0][2].area
    full=max(t for b,t,p in bands if p.area > main_area*.5)
    floors=int(record['levels'])
    detail=detail_for(profile,record,grammar)
    core_finish=detail.get('riser_finish')
    # The tall, mapped roof blocks supply the visible vertical finish zones;
    # exclude roof caps and do not invent a shaft under a flat roof.
    core_mask=(union_all([p for b,t,p in bands if t>full+.65 and p.area<main_area*.35]).buffer(.08)
               if core_finish else Polygon())
    for ix,(base,top,plan) in enumerate(bands):
        next_plan=(bands[ix+1][2] if ix+1<len(bands) and abs(bands[ix+1][0]-top)<.01 else Polygon())
        is_cap=top-base<.65 and base>0
        for g in polygons(plan):
            material='paint-grey' if is_cap else wall
            if kind=='recess':
                recessed_wall(out.part(material),g,base,top,full,floors,fnx,fny,profile)
            elif not core_mask.is_empty:
                cladded_wall(out,g,base,top,full,floors,core_mask,material,core_finish)
            else:
                walls(out.part(material),g,base,top)
            if base<.01 and top>2:
                for skirt in polygons(g.buffer(.018,join_style=2)):
                    walls(out.part('granite-grey'),skirt,0.,.50)
        roof=plan.difference(next_plan)
        for g in polygons(roof):
            if g.area<.05: continue
            flat(out.part(grammar['roof']['material']),g,top)
            roof_edges(out,g,top,kind,abs(top-full)<.02 and next_plan.is_empty,detail.get('roof_rim'))
            if detail.get('solar') and abs(top-full)<.02 and g.area>100.:
                solar_rows(out,g,top,(fnx,fny),detail['solar'])
    if 'courtyard_frame' in detail:
        courtyard_frame(out,bands,full,floors,(fnx,fny),profile,detail['courtyard_frame'])
    pitch=profile['pitch_m']
    for floor_no in range(floors):
        z=floor_no*full/floors; fh=full/floors
        plans=[p for low,high,p in bands if low<=z+fh*.55<high]
        if not plans: continue
        plan=plans[0]
        for polygon in polygons(plan):
            for _,ring in rings(polygon):
                for a,b in pairwise(ring):
                    dx,dy=b[0]-a[0],b[1]-a[1]; length=hypot(dx,dy)
                    if length<4.4: continue
                    nx,ny=dy/length,-dx/length; yaw=atan2(-nx,ny)
                    alignment=nx*fnx+ny*fny
                    longwall=abs(alignment)>.78 and length>9
                    # On the newer blocks the horizontal floor edge is continuous;
                    # separate box balconies alone lose the real slab-and-frame grid.
                    if longwall and 'floor_ledge_m' in profile and floor_no>0:
                        depth=profile['floor_ledge_m']
                        slab=Polygon([a,b,(b[0]+nx*depth,b[1]+ny*depth),(a[0]+nx*depth,a[1]+ny*depth)])
                        mat=out.part('concrete-light')
                        walls(mat,slab,z-.13,z,occlude_foot=False)
                        flat(mat,slab,z); flat(mat,slab,z-.13,up=False)
                    count=max(1,floor((length-1.05)/pitch)) if longwall else 1
                    if longwall and floor_no==floors-1 and (brow:=detail.get('upper_brow')):
                        edge_box(out.part('concrete-light'),a,b,0.,length,0.,brow['depth_m'],
                                 z+2.22,z+2.22+brow['height_m'])
                    pair=detail.get('paired_bays',{}) if longwall and alignment>0 and floor_no>0 else {}
                    centres=list(bay_centres(length,count,pair.get('shift_m',0.)))
                    for i,u in enumerate(centres):
                        # Map centre on its wall (not the centre of a mass bounding box).
                        t=u/length; x=a[0]+dx*t; y=a[1]+dy*t
                        pos=lambda cid,params,dz: out.placements.append(Placement(cid,params,x+nx*.018,y+ny*.018,z+dz,yaw))
                        can_deck=longwall and alignment>0 and floor_no>0 and kind!='quiet'
                        if not core_mask.is_empty and core_mask.covers(Point(x,y)):
                            # Dark mapped ends retain their contrasting bands, not borrowed balcony bays.
                            continue
                        if longwall and kind=='classic' and floor_no==floors-1:
                            pos('window-ribbon',{'w_m':2.55,'h_m':1.15},1.0)
                        elif can_deck:
                            if pair and i%2==0 and i+1<count:
                                edge_box(out.part('concrete-light'),a,b,u-profile['bay_width_m']/2,
                                         centres[i+1]+profile['bay_width_m']/2,0.,pair['sill_m'],z-.13,z+.04)
                            if pair and i+1<count and i%2==1:
                                seam=(centres[i+1]-u)/2
                                # A single-column grille uses half its pitch for the visible slat.
                                out.placements.append(Placement('vent-grid',{'w_m':2*pair['vent_w_m'],'h_m':1.15,'cols':1,'rows':7},
                                        x+nx*.025+dx/length*seam,y+ny*.025+dy/length*seam,z+1.04,yaw))
                            pos('residence-balcony',{'w_m':detail.get('bay_width_m',profile['bay_width_m']),
                                'depth_m':detail.get('balcony_m',profile['balcony_m']),
                                'frame':kind in ('court','new','recess'),'recessed':kind=='recess','drying':kind!='quiet',
                                **({'open_rail':True} if detail.get('open_rail') else {})},.05)
                        else:
                            pos('window-casement',{'w_m':1.7 if longwall else .95,'h_m':1.45 if longwall else 1.2},.85)
                            if longwall and alignment<0 and floor_no>0 and i%3==1 and kind!='quiet':
                                out.placements.append(Placement('ac-condenser',{},x+nx*.26+dx/length*1.32,
                                      y+ny*.26+dy/length*1.32,z+.58,yaw))
    return out


def roof_edges(out, g, top, profile, lower_roof, finish=None):
    """Raised lip is on the perimeter of the visible roof, including its setbacks."""
    from .building import Placement
    if g.area < 8.0: return
    finish=finish or {}
    deck=g.buffer(-finish.get('width_m',.19),join_style=2)
    if deck.is_empty: return
    rim=g.difference(deck)
    for piece in polygons(rim):
        if piece.area<.02: continue
        face=out.part(finish.get('material','granite-grey'))
        height=finish.get('height_m',.22)
        walls(face,piece,top,top+height,occlude_foot=False)
        flat(face,piece,top+height)
    if not lower_roof or profile!='classic' or g.area<240:
        return
    # Northern roof runs have a squat end riser. Project inwards off a transverse
    # edge and fit the *whole* footprint on the roof; do not scatter roof boxes
    # on terraces or duplicate higher roof masses already present in the map.
    fnx,fny=frontage(g); w,d,h=4.2,3.6,2.45
    candidates=[]
    for a,b in pairwise(next(rings(g))[1]):
        dx,dy=b[0]-a[0],b[1]-a[1]; length=hypot(dx,dy)
        if length<w+.4: continue
        tx,ty=dx/length,dy/length; nx,ny=ty,-tx
        if abs(nx*fnx+ny*fny)>.47: continue
        px,py=(a[0]+b[0])/2,(a[1]+b[1])/2
        x,y=px-nx*(d/2+.6),py-ny*(d/2+.6)
        hull=Polygon([(x+sx*tx+sy*nx,y+sx*ty+sy*ny)
                      for sx,sy in ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))])
        if deck.covers(hull):
            candidates.append((length,x,y,atan2(-nx,ny)))
    if not candidates: return
    _,x,y,yaw=max(candidates)
    out.placements.append(Placement('roof-headhouse',{'w_m':w,'d_m':d,'h_m':h},x,y,top,yaw))


def yards(layers,local,entries):
    """Green courts between the named blocks. No new walk-graph edges or inferred entrances."""
    from shapely.geometry import shape
    footprints={f['properties']['id']:f for f in layers['buildings']}
    greens=union_all([local(shape(f['geometry'])) for f in layers['greens']])
    result=[]
    for entry in entries:
        neighborhood=union_all([local(shape(footprints[bid]['geometry'])) for bid in entry['buildings']])
        patch=greens.intersection(neighborhood.buffer(entry['reach_m']))
        if not patch.is_empty:
            result.append((entry['id'],patch,{'species':'camphor','setback_m':.65,'size_factor':1.,
                          'coverage':entry['coverage'],'source':'residence-yard'}))
    return result


def recessed_wall(part, polygon, low, high, full, floors, fnx, fny, profile):
    """Open the front face geometrically; keep all gables, rear faces and blind sills."""
    fh=full/floors
    shift=profile.get('detail',{}).get('paired_bays',{}).get('shift_m',0.)
    for _,ring in rings(polygon):
        for a,b in pairwise(ring):
            dx,dy=b[0]-a[0],b[1]-a[1]; length=hypot(dx,dy)
            if length<.001: continue
            tx,ty=dx/length,dy/length; nx,ny=ty,-tx
            def face(x0,x1,z0,z1,offset=0.):
                if x1<=x0 or z1<=z0: return
                def at(x,z): return a[0]+tx*x+nx*offset,a[1]+ty*x+ny*offset,z
                part.quad(at(x0,z0),at(x1,z0),at(x1,z1),at(x0,z1),
                          (x0,z0),(x1,z0),(x1,z1),(x0,z1),
                          (.64,.64,.81,.81) if offset<0 else (.65,.65,1.,1.) if z0<.1 else (1.,)*4)
            if nx*fnx+ny*fny<=.78 or length<=9.:
                face(0,length,low,high);continue
            n=max(1,floor((length-1.05)/profile['pitch_m']))
            half=profile['bay_width_m']/2-.03
            previous=low
            for j in range(1,floors):
                z0=max(low,j*fh+.05);z1=min(high,j*fh+.05+2.85)
                if z1<=z0:continue
                face(0,length,previous,z0);edge=0.
                for x in bay_centres(length,n,shift):
                    face(edge,x-half,z0,z1)
                    face(x-half,x+half,z0,z1,-profile['balcony_m']-.045)
                    edge=x+half
                face(edge,length,z0,z1);previous=z1
            face(0,length,previous,high)

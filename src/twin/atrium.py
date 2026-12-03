"""Convert survey envelopes into their architectural parts; no reference pixels enter the package.

The local profile looks in from the forecourt: u runs into the building, v is left
when viewed from outside. The grammar names the map forms rather than copying their coordinates.
"""
from __future__ import annotations

import math

from shapely.geometry import Polygon, box as rect
from shapely.ops import unary_union

from . import lettering
from .mesh import box, flat, walls


def masses(index, ids):
    for key in ids:
        if key not in index:
            raise ValueError(f'unknown building form {key!r}')
        yield from index[key]


def mapped_shells(profile, index):
    """Only occupied building wings receive ordinary floor/window rules."""
    return list(masses(index, profile['shells']))


class Frame:
    def __init__(self, facing):
        self.u, self.v = {'W': ((1, 0), (0, 1)), 'S': ((0, 1), (-1, 0)),
                          'E': ((-1, 0), (0, -1)), 'N': ((0, -1), (1, 0))}[facing]

    def xy(self, u, v):
        return self.u[0]*u + self.v[0]*v, self.u[1]*u + self.v[1]*v

    def bounds(self, shape):
        points = [(x*self.u[0]+y*self.u[1], x*self.v[0]+y*self.v[1])
                  for x, y in shape.envelope.exterior.coords]
        return min(u for u,v in points), min(v for u,v in points), max(u for u,v in points), max(v for u,v in points)

    def slab(self, part, u0, v0, z0, u1, v1, z1, *, underside=False):
        (a,b),(c,d) = self.xy(u0, v0), self.xy(u1, v1)
        box(part, min(a,c), min(b,d), z0, max(a,c), max(b,d), z1, bottom=underside)

    def poly(self, u0,v0,u1,v1):
        a,b = self.xy(u0,v0); c,d = self.xy(u1,v1)
        return rect(min(a,c),min(b,d),max(a,c),max(b,d))


def prism(part, poly, z0, z1):
    walls(part,poly,z0,z1,occlude_foot=False)
    flat(part,poly,z1)
    if z0 > 0:
        flat(part,poly,z0,up=False)


def assemble(out, profile, index, rooms, wall, signs):
    from .building import Placement, room_at
    frame = Frame(profile['facing'])
    slab = frame.slab
    def at(key):
        records = list(masses(index,[profile[key]]))
        return frame.bounds(unary_union([g for g,_,_ in records])), max(t for _,_,t in records)
    stone, trim, metal = out.part(wall), out.part('granite-grey'), out.part('alu-grey')
    pane = out.part('glass-blue')
    step, _ = at('steps')
    canopy, can_top = at('canopy')
    glass, glass_top = at('atrium')
    rim, rim_top = at('crown')
    _, cap_top = at('crown_cap')
    shell = mapped_shells(profile,index)
    roof_level = max(top for _,_,top in shell)
    u0, v0, u1, v1 = glass
    v_center = (v0 + v1)/2.
    w = v1-v0
    tiers = int(profile['risers'])
    rises = profile['rise_m']
    run = profile['tread_m']
    landing = profile['landing_m']
    # The survey stair segment records an average top for a sloping profile,
    # not the upper landing; project a regular flight backwards from the doors.
    toe = u0-landing-run*tiers
    left,right = step[1],step[3]
    for i in range(tiers):
        u=toe+i*run
        slab(trim,u,left,0.,u+run,right,(i+1)*rises)
        # Riser paint is vertical. Walking surfaces remain grey stone even
        # when viewed from above. The warm band is a semantic approximation.
        if 'riser_paint' in profile:
            def paint(mat, l, r, offset):
                z0,z1=i*rises+.012,(i+1)*rises-.012
                a,b=frame.xy(u-offset,r); c,d=frame.xy(u-offset,l)
                # From above, local +v is to the viewer's left at an inward +u facade.
                out.part(mat).quad((a,b,z0),(c,d,z0),(c,d,z1),(a,b,z1),(r,z0),(l,z0),(l,z1),(r,z1))
            paint(profile['riser_paint'],left+.22,right-.22,.025)
            t=i/max(1,tiers-1)
            v=left+(right-left)*(.30+.40*t+.10*math.sin(t*math.pi*2))
            paint('concrete-light',v-.72,v+.72,.052)
            paint('roof-terracotta',v+.76,v+1.24,.052)
    floor = tiers*rises
    slab(trim,toe+tiers*run,left,0.,u0+.12,right,floor)
    for v in (left+.13, right-.13):
        for i in range(tiers+1):
            u = toe+i*run
            z = max(rises,i*rises)
            if i%3 == 0 or i == tiers:
                slab(metal,u-.035,v-.035,z,u+.035,v+.035,z+1.)
            if i<tiers:
                # A continuous inclined handrail, not a staircase of disconnected horizontal bars.
                for h in (.52,1.):
                    a,b=frame.xy(u,v-.035); c,d=frame.xy(u+run,v-.035)
                    e,f=frame.xy(u+run,v+.035); j,k=frame.xy(u,v+.035)
                    za,zb=i*rises+h,(i+1)*rises+h
                    metal.quad((a,b,za),(c,d,zb),(e,f,zb),(j,k,za),(u,0),(u+run,0),(u+run,.07),(u,.07))
                    metal.quad((c,d,zb-.06),(c,d,zb),(a,b,za),(a,b,za-.06),(u+run,0),(u+run,.06),(u,.06),(u,0))
        slab(metal,toe+tiers*run,v-.035,floor+.94,u0,v+.035,floor+1.)
    # A recessed glazed entrance flanked by independently rising stone bookends.
    slab(pane,u0+.05,v0,0,u1,v1,glass_top)
    yaw = math.atan2(frame.u[0],-frame.u[1])
    cols,rows=profile['glass_grid']
    bay, band=w/cols,glass_top/rows
    for j in range(cols):
        v=v0+(j+.5)*bay
        for row in range(rows):
            z=row*band
            x,y=frame.xy(u0,v); rx,ry=frame.xy(u0+1.6,v)
            room=room_at(rooms,out.id,min(5,1+int((z+band*.5)/4.05)),rx,ry)
            out.placements.append(Placement('curtain-wall',{'w_m':bay,'h_m':band,'grid_m':[bay,band]},x,y,z,yaw,room))
    # Top-hung opening lights are actual inclined panes. They remain local
    # variations within the same continuous curtain grid.
    for j,row in profile.get('opening_lights',[]):
        if not (0<=j<cols and 0<=row<rows):
            raise ValueError('opening light outside glass grid')
        vl=v0+j*bay+.09;vr=vl+bay-.18
        z1=(row+.76)*band;z0=z1-band*.47
        vertices=[(*frame.xy(u0-.38,vr),z0),(*frame.xy(u0-.38,vl),z0),
                  (*frame.xy(u0-.10,vl),z1),(*frame.xy(u0-.10,vr),z1)]
        out.part('glass-dark').quad(*vertices,(vr,z0),(vl,z0),(vl,z1),(vr,z1))
        slab(metal,u0-.40,vl,z0-.05,u0-.32,vr,z0+.04,underside=True)
    for vl, vr in [(rim[1],v0), (v1,rim[3])]:
        slab(stone,rim[0]+1.0,vl,0,rim[2],vr,rim_top)
        v=(vl+vr)/2
        for i in range(5):
            x,y=frame.xy(rim[0]+.99,v)
            out.placements.append(Placement('window-casement',{'w_m':1.7,'h_m':3.55},x,y,1.45+i*4.65,yaw))
    depth = u0-canopy[0]
    canopy_w = canopy[3]-canopy[1]
    for i in range(13):
        vl=v_center-canopy_w/2+i*canopy_w/13; vr=vl+canopy_w/13
        slab(pane,u0-depth,vl,can_top-.14,u0,vr-.045,can_top,underside=True)
        slab(metal,u0-depth,vl-.03,can_top-.22,u0+.02,vl+.04,can_top+.02,underside=True)
    slab(metal,u0-depth-.06,v_center-canopy_w/2,can_top-.3,u0-depth+.09,v_center+canopy_w/2,can_top+.05,underside=True)
    # The entrance exists at the top of the flight, not below a free-standing blue wall.
    door=profile['door_width_m']
    slab(out.part('glass-dark'),u0-.14,v_center-door/2,floor,u0-.03,v_center+door/2,floor+3.1)
    for i in range(5):
        v=v_center-door/2+i*door/4
        slab(metal,u0-.19,v-.045,floor,u0-.10,v+.045,floor+3.10)
    for z in (floor+.12,floor+3.03):
        slab(metal,u0-.20,v_center-door/2,z,u0-.1,v_center+door/2,z+.08)
    # Slender beam above the canopy keeps the lettering legible without a photo billboard.
    slab(out.part('paint-navy'),u0-depth-.12,v_center-canopy_w/2,can_top+.05,
         u0-depth+.02,v_center+canopy_w/2,can_top+1.03,underside=True)
    right = (-frame.v[0], -frame.v[1])
    name = lettering.get(signs, profile['canopy_sign'])
    lettering.write(out.part(name.material), name, frame.xy(u0-depth-.17,v_center), right, can_top+.10)
    # Crown, with sky visible between the louvres and beneath the projecting eave.
    for u in (rim[0],rim[2]-1.):
        slab(stone,u,rim[1],rim_top-1.,u+1.,rim[3],cap_top,underside=True)
    for v in (rim[1],rim[3]-.8):
        slab(stone,rim[0],v,rim_top-.8,rim[2],v+.8,cap_top,underside=True)
    for j in range(5):
        v=v0+w*j/4
        slab(stone,u0+.65,v-.12,glass_top,u0+1.08,v+.12,rim_top-.7)
    for i in range(profile['fin_count']):
        z=glass_top+.25+i*(rim_top-glass_top-1.4)/profile['fin_count']
        slab(metal,u0-.07,v0+.2,z,u0+.24,v1-.2,z+.07,underside=True)
    for j in range(13):
        v=rim[1]+(rim[3]-rim[1])*(j+.5)/13.
        width=(rim[3]-rim[1])/13.-.68
        slab(out.part('stone-dark-grey'),rim[0]+.85,v-width/2,rim_top-.14,
             rim[2]-.8,v+width/2,rim_top+.15,underside=True)
    name = lettering.get(signs, profile['crown_sign'])
    lettering.write(out.part(name.material), name, frame.xy(u0-.24,v_center), right, glass_top+.60)
    # Raised internal roof court: shallow court floor is separate from the two
    # deep side light wells. Neither a roof-sized filled block nor a through-hole.
    well=profile['roof_well']
    whole=frame.bounds(unary_union([g for g,_,_ in shell]))
    back=whole[2]-well['back_inset_m']
    central_width=(v1-v0)+2.*well['side_flange_m']
    side0,side1=v_center-central_width/2,v_center+central_width/2
    surround=frame.poly(rim[2]-.75,side0,back,side1)
    inset=well['wall_width_m']
    inner=frame.poly(rim[2]-.75+inset,side0+inset,back-inset,side1-inset)
    roof_z=cap_top-.65
    floor_z=roof_z-well['floor_down_m']
    # Outer and court walls use stone, the horizontal roof is less reflective.
    ring=surround.difference(inner)
    walls(stone,ring,roof_level,roof_z)
    flat(out.part('stone-dark-grey'),ring,roof_z)
    flat(trim,inner,floor_z)
    # Dark, continuous ventilating bands directly under the upper wing eaves.
    # Operate on front-facing edges of the actual upper-wing polygons, not
    # across intervening setbacks and light wells.
    from .mesh import rings
    for poly,base,top in shell:
        if top<roof_level-.1 or poly.area<450: continue
        for kind,path in rings(poly.simplify(.8,preserve_topology=True)):
            if kind!='outer':continue
            for a,b in zip(path,path[1:]):
                ax,ay=a;bx,by=b;nx,ny=by-ay,ax-bx
                length=math.hypot(nx,ny)
                if length<6 or (nx*frame.u[0]+ny*frame.u[1])/length>-.993:continue
                uu=[p[0]*frame.u[0]+p[1]*frame.u[1] for p in (a,b)]
                vv=sorted(p[0]*frame.v[0]+p[1]*frame.v[1] for p in (a,b))
                if max(uu)>whole[0]+(whole[2]-whole[0])*.43:continue
                u=min(uu)-.12;vl,vr=vv[0]+.25,vv[-1]-.25
                hh=profile['wing_louvre_depth_m']
                slab(out.part('paint-navy'),u-.03,vl,top-hh,u+.12,vr,top-.09)
                for k in range(5):
                    z=top-hh+(k+.45)*(hh-.1)/5.
                    slab(metal,u-.08,vl,z,u+.02,vr,z+.045)
    for e in profile['roof_rims']:
        for shape,_,top in masses(index,[e]):
            prism(stone,shape,roof_level-.08,top)
    for e in profile['plant_units']:
        for shape,_,top in masses(index,[e]):
            a,b,c,d=frame.bounds(shape)
            slab(trim,a,b,roof_level,c,d,roof_level+.28)
            for j in range(4):
                width=(d-b)/4
                for i in range(2):
                    depth=(c-a)/2
                    slab(stone,a+depth*i+.1,b+j*width+.09,roof_level+.28,a+depth*(i+1)-.1,b+(j+1)*width-.09,top+.35)
                    z=top+.36
                    slab(trim,a+depth*i+.38,b+j*width+.36,z,a+depth*(i+1)-.38,b+(j+1)*width-.36,z+.07)
    # Two inset rooftop panel fields flank the atrium. The roof support check
    # deliberately rejects individual modules falling over any mapped void.
    upper=unary_union([g for g,_,top in shell if abs(top-roof_level)<.1])
    for side in (-1,1):
        offset=.82*(whole[3]-v_center if side==1 else v_center-whole[1])
        for i in range(5):
            for j in range(3):
                u=whole[2]-22+i*2.45; v=v_center+side*offset+j*1.65
                plan=frame.poly(u,v,u+2.33,v+1.55)
                if upper.covers(plan.buffer(.15)):
                    slab(out.part('paint-navy'),u,v,roof_level+.43,u+2.33,v+1.55,roof_level+.55)

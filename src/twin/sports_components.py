"""Low-poly, reusable sports equipment. +Y points into the court / up the stand."""
from __future__ import annotations
import math
from .mesh import Part, box, cylinder


def line3(part,a,b,r,*,sides=5):
    """Tube around a free 3-D axis, no caps; for short braces and goal posts."""
    x,y,z=[b[i]-a[i] for i in range(3)];l=math.sqrt(x*x+y*y+z*z)
    if l<1e-6:return
    x,y,z=x/l,y/l,z/l
    if abs(z)<.8:
        d=math.hypot(x,y);e=(y/d,-x/d,0.)
    else:
        d=math.hypot(x,z);e=(-z/d,0,x/d)
    f=(y*e[2]-z*e[1],z*e[0]-x*e[2],x*e[1]-y*e[0])
    rims=[tuple(r*(e[i]*math.cos(2*math.pi*j/sides)+f[i]*math.sin(2*math.pi*j/sides)) for i in range(3)) for j in range(sides)]
    plus=lambda p,v:tuple(p[i]+v[i] for i in range(3))
    for j,v in enumerate(rims):
        w=rims[(j+1)%sides]
        part.quad(plus(a,v),plus(a,w),plus(b,w),plus(b,v),(j,0),(j+1,0),(j+1,l),(j,l))


def football_goal(p):
    q=Part('frame');w=p['w_m']/2;h=p['h_m']
    for s in (-1,1):
        line3(q,(s*w,0,0),(s*w,0,h),.064)
        line3(q,(s*w,-1.5,.06),(s*w,-.6,h),.032)
        line3(q,(s*w,0,h),(s*w,-.6,h),.038)
        line3(q,(s*w,-1.5,.06),(s*w,0,.06),.033)
    line3(q,(-w,0,h),(w,0,h),.064)
    line3(q,(-w,-1.5,.06),(w,-1.5,.06),.033)
    return {'frame':q}


def basket_goal(p):
    q=Part('frame'); b=Part('backboard'); rim=Part('rim')
    box(q,-.35,-.5,0,.35,.65,.24);box(q,-.1,-.05,.24,.1,.18,2.9)
    line3(q,(0,.1,2.55),(0,2.12,3.45),.078)
    box(b,-.9,2.14,3.0,.9,2.21,4.05)
    for i in range(12):
        def pt(a):return (.225*math.cos(a),2.46+.225*math.sin(a),3.05)
        line3(rim,pt(2*math.pi*i/12),pt(2*math.pi*(i+1)/12),.018,sides=4)
    return {'frame':q,'backboard':b,'rim':rim}


def court_net(p):
    q=Part('frame');n=Part('net');w=p['w_m']/2;h=p['h_m']
    for sign in [-1,1]: cylinder(q,0,sign*w,.052,0,h+.13,8)
    box(n,-.02,-w,h-.055,.02,w,h)
    bottom=max(.08,h-1)
    for i in range(4):
        z=bottom+(h-bottom)*i/4;box(n,-.009,-w,z,.009,w,z+.012)
    for j in range(1,round(w*3)):
        y=-w+2*w*j/round(w*3);box(n,-.009,y,bottom,.009,y+.012,h)
    return {'frame':q,'net':n}


def court_fence(p):
    q,n=Part('post'),Part('wire');w=p['w_m'];h=p['h_m'];a=-w/2;b=w/2
    box(q,a,-.035,0,a+.065,.035,h);box(q,a,-.035,h-.055,b,.035,h)
    # The mesh is represented by open rails and wire, not an opaque wall.
    for z in (.4,h*.52,h-.45):box(n,a,-.009,z,b,.009,z+.021)
    for j in range(1,7):
        x=a+j*w/7;box(n,x,-.009,.05,x+.018,.009,h-.05)
    return {'post':q,'wire':n}


def court_light(p):
    q=Part('pole');g=Part('lamp')
    cylinder(q,0,0,.105,0,8.,8);box(q,-.65,-.08,7.85,.65,.08,8.)
    for sign in [-1,1]:
        x=sign*.46;box(g,x-.17,-.19,7.89,x+.17,.2,8.15,bottom=True)
    return {'pole':q,'lamp':g}


def bleacher(p):
    body,seat,marker=Part('body'),Part('seat'),Part('stripe')
    w=p['w_m'];d=p['tread_m'];r=p['rise_m'];n=int(p['rows'])
    # Alternating banks separated by open stair aisles. Underside stands on
    # columns above a rear concourse rather than a solid rectangular block.
    base=1.3
    for i in range(n):
        z=base+i*r
        box(body,-w/2,i*d,z-.42,w/2,(i+1)*d,z,bottom=True)
        strip=seat if p.get('accent',0)!=1 else marker
        box(strip,-w/2+.6,i*d+.05,z,w/2-.6,i*d+.31,z+.13)
    # Street-level service windows under the seat banks and a continuous front fascia.
    box(body,-w/2,-.1,.96,w/2,.25,1.42)
    for x in [-w*.45,0,w*.45]:box(body,x-.15,-.02,0,x+.15,.7,1.15)
    for x in (-w*.4,w*.4):
        for j in (1,n//2,n-1):
            box(body,x-.18,j*d,0,x+.18,j*d+.36,base+j*r-.38)
    return {'body':body,'seat':seat,'stripe':marker}


def stand_canopy(p):
    q,steel=Part('skin'),Part('steel');w=p['w_m'];d=p['d_m']
    z0,z1=p['rim0_m'],p['rim1_m'];back=d+.65;front=p.get('front0_m',-1.);front1=p.get('front1_m',front)
    top=[(-w/2,front,z0),(w/2,front1,z1),(w/2,back,z1-1.),(-w/2,back,z0-1.)]
    bot=[(x,y,z-.24) for x,y,z in top];uv=([0.,0.],[w,0.],[w,d],[0.,d])
    q.quad(*top,*uv);q.quad(*bot[::-1],*uv[::-1])
    for i in range(4):
        j=(i+1)%4;q.quad(top[j],top[i],bot[i],bot[j],(w,0),(0,0),(0,.24),(w,.24))
    x=-w/2+.24; h=z0-1.4
    cylinder(steel,x,back-.8,.2,0,h,8); line3(steel,(x,back-.8,h*.7),(x,front+.4,z0-.33),.14)
    return {'skin':q,'steel':steel}

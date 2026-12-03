"""Small public entrance landmarks, located by an existing named map place."""
from __future__ import annotations

import math
from shapely.geometry import shape

from .mesh import Part, box


def pavilion(p):
    """One visible pair of pale walls and open cyan pergolas; no access or interior model."""
    shell, rim, glazing = (Part(k) for k in ('wall','rim','glazing'))
    w,d,h=p['width_m'],p['depth_m'],p['height_m']
    span=p['pair_spacing_m']
    if not (w>2 and d>2 and h>2 and span>w):
        raise ValueError('invalid gateway exterior dimensions')
    for sign in (-1,1):
        x=sign*span/2
        box(shell,x-w*.57,-d*.58,0.,x+w*.45,d*.44,.15)
        box(shell,x-w*.40,-d*.41,0,x+w*.40,d*.30,h*.82)
        box(shell,x+w*.04,-d*.30,h*.81,x+w*.39,d*.31,h*1.13)
        box(rim,x+w*.05,-d*.32,h*1.12,x+w*.40,d*.32,h*1.16)
        for y in (-d*.421, d*.31):
            box(glazing,x-w*.315,y,h*.18,x+w*.27,y+.06,h*.66)
            for i in (0,1,2):
                xx=x-w*.18+w*.17*i
                box(shell,xx,y-.03,h*.18,xx+.09,y+.09,h*.66)
        # The photograph resolves an open slatted rim beside each taller end.
        for xx in (x-w*.51,x-w*.04):
            box(rim,xx,-d*.54,h*.895,xx+.16,d*.43,h*.99)
        for yy in (-d*.54,d*.43):
            box(rim,x-w*.51,yy,h*.895,x-w*.02,yy+.13,h*.99)
        for i in range(1,6):
            xx=x-w*.51+i*w*.48/6
            box(rim,xx,-d*.54,h*.93,xx+.105,d*.43,h*.97)
        for xx in (x-w*.49,x-w*.045):
            box(shell,xx,-d*.53,0,xx+.15,-d*.53+.15,h*.90)
    return {'wall':shell,'rim':rim,'glazing':glazing}


def layout(layers, local, entries):
    from .building import Placement
    places={f['properties']['id']:f for f in layers['places']}
    seen=set(); result=[]
    for item in entries:
        name=item['place']
        if name in seen or name not in places:
            raise ValueError(f'unknown or repeated mapped gateway {name!r}')
        seen.add(name)
        if item.get('model') is None:
            continue
        g=local(shape(places[name]['geometry']))
        if g.geom_type!='Point':
            raise ValueError(f'{name}: gate landmark requires a mapped point')
        result.append(Placement(item['model'],item.get('params',{}),g.x,g.y,.04,math.radians(item['yaw_deg'])))
    return result

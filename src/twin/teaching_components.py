"""Reusable courtyard and roof assemblies, in the component's own metre frame."""
from .mesh import Part, box


def gallery(p):
    """A single exterior walkway bay: deck, square end supports and an open balustrade."""
    w, d, h, slab, rail = (p[k] for k in ('w_m', 'd_m', 'h_m', 'slab_m', 'rail_m'))
    deck, metal = Part('deck'), Part('rail')
    box(deck, -w / 2, 0., 0., w / 2, d, slab, bottom=True)
    # Carry each bay at the centre: adjacent ends meet without duplicated paired posts.
    half = .115
    box(deck, -half, d - .30, slab, half, d - .07, h)
    if rail:
        for z in (.38, .66, rail):
            box(metal, -w / 2, d - .08, z + slab, w / 2, d - .03, z + slab + .045)
        for f in (-.47, .47):
            box(metal, f*w-.025, d-.09, slab, f*w+.025, d-.02, slab+rail)
    return {'deck': deck, 'rail': metal}


def classroom_doorlight(p):
    """A single dark door and a separate strip clerestory set along the corridor wall."""
    w,h,f = (p[k] for k in ('w_m','h_m','frame_m'))
    door_w, door_h = min(.90,w*.31), min(2.08,h-.30)
    jamb, leaf, pane = Part('frame'), Part('leaf'), Part('glass')
    x = -w/2 + door_w/2
    box(leaf, x-door_w/2,.01,0,x+door_w/2,.07,door_h)
    box(jamb,x-door_w/2-f,0,0,x-door_w/2,.105,door_h+f)
    box(jamb,x+door_w/2,0,0,x+door_w/2+f,.105,door_h+f)
    box(jamb,x-door_w/2,0,door_h,x+door_w/2,.105,door_h+f)
    # Window and narrow door vision panel face the occupied courtyard (+Y).
    def glass(x0,x1,z0,z1,y):
        pane.quad((x1,y,z0),(x0,y,z0),(x0,y,z1),(x1,y,z1),
                  (x1,z0),(x0,z0),(x0,z1),(x1,z1))
    glass(x-.08,x+.08,1.0,1.8,.075)
    l,r,lo = x+door_w/2+.16,w/2,door_h-.03
    if r>l:
        glass(l,r,lo,h,.025)
        for a,b in ((l-f,l),((l+r)/2-f/2,(l+r)/2+f/2),(r,r+f)):
            box(jamb,a,0,lo-f,b,.095,h+f)
        for a,b in ((lo-f,lo),(h,h+f)):
            box(jamb,l,0,a,r,.095,b)
    return {'frame': jamb, 'leaf': leaf, 'glass': pane}


def roof_pyramids(p):
    """Rows of four-sided glazed lanterns on a common low upstand."""
    w,d,h = (p[k] for k in ('w_m','d_m','h_m'))
    rows,cols = int(p['rows']),int(p['cols'])
    if min(w,d,h,rows,cols)<=0:
        raise ValueError('roof-pyramids requires positive dimensions and row/column counts')
    base,glass=Part('frame'),Part('glass')
    box(base,-w/2,-d/2,0,w/2,d/2,.18)
    for row in range(rows):
        for col in range(cols):
            x0=-w/2+col*w/cols+.055; x1=-w/2+(col+1)*w/cols-.055
            y0=-d/2+row*d/rows+.055; y1=-d/2+(row+1)*d/rows-.055
            peak=((x0+x1)/2,(y0+y1)/2,h)
            corners=[(x0,y0,.18),(x1,y0,.18),(x1,y1,.18),(x0,y1,.18)]
            for a,b in zip(corners,corners[1:]+corners[:1]):
                glass.tri(a,b,peak,(0,0),(1,0),(.5,1))
    return {'frame':base,'glass':glass}


def vent_grid(p):
    """A group of separated shaded openings; the opaque gaps remain the authored wall."""
    cols, rows = int(p['cols']), int(p['rows'])
    w, h = p['w_m'], p['h_m']
    part = Part('recess')
    if min(w,h,rows,cols) <= 0:
        raise ValueError('vent grid dimensions and counts must be positive')
    for row in range(rows):
        for col in range(cols):
            x = (col+.5)*w/cols - w/2
            z = (row+.5)*h/rows
            a, b = .25*w/cols, .30*h/rows
            part.quad((x+a,.022,z-b),(x-a,.022,z-b),(x-a,.022,z+b),(x+a,.022,z+b),
                      (0,0),(1,0),(1,1),(0,1),(.7,.7,.85,.85))
    return {'recess':part}


def roof_riser(p):
    """Stair/lift headhouse with a shallow darker coping and capped ventilation."""
    w, d, h = (p[k] for k in ('w_m', 'd_m', 'h_m'))
    body, coping, vent = Part('body'), Part('coping'), Part('vent')
    if min(w, d) <= .8 or h <= .7:
        raise ValueError('roof riser dimensions have to support coping and vent')
    box(body, -w/2, -d/2, 0., w/2, d/2, h-.26)
    rim = p.get('rim_m')
    if rim is None:
        box(coping, -w/2-.10, -d/2-.10, h-.26, w/2+.10, d/2+.10, h, bottom=True)
    else:
        # The roof is pale inside a raised dark return, not a dark solid plate over the building.
        if not .12 <= rim < min(w,d)/4:
            raise ValueError('invalid headhouse rim width')
        u, v = w/2+.10, d/2+.10
        for y in (-v,v-rim):
            box(coping,-u,y,h-.26,u,y+rim,h,bottom=True)
        for x in (-u,u-rim):
            box(coping,x,-v+rim,h-.26,x+rim,v-rim,h,bottom=True)
    for x in (-w*.21, 0., w*.21):
        box(vent, x-.10, d/2, h-.84, x+.10, d/2+.028, h-.37)
    return {'body': body, 'coping': coping, 'vent': vent}


def roof_unit_row(p):
    """Parallel fan units on a continuous steel base, one footprint for the authored row."""
    w, d, h = (p[k] for k in ('w_m', 'd_m', 'h_m'))
    n = p['units']
    if type(n) is not int or not 1 <= n <= 20 or w/n <= .42 or d <= .35 or h <= .40:
        raise ValueError('equipment row needs room for each unit and the support rails')
    cabinets, metal, grilles = Part('cabinet'), Part('metal'), Part('grille')
    for y in (-d*.34, d*.34):
        box(metal, -w/2, y-.035, 0., w/2, y+.035, .15)
    cell = w/n
    for i in range(n):
        x = (i+.5)*cell - w/2
        box(cabinets, x-cell*.36, -d/2+.035, .15, x+cell*.36, d/2-.08, h)
        box(grilles, x-cell*.26, d/2-.078, h*.45, x+cell*.26, d/2-.048, h*.80)
    return {'cabinet': cabinets, 'metal': metal, 'grille': grilles}


def roof_service_frame(p):
    """Open metal superstructure whose silhouette reads independently of a solid headhouse."""
    w, d, h = (p[k] for k in ('w_m', 'd_m', 'h_m'))
    if min(w, d, h) <= .5:
        raise ValueError('roof service frame dimensions must exceed the section')
    frame = Part('frame')
    t = .16
    for x in (-w/2, w/2-t):
        for y in (-d/2, d/2-t):
            box(frame, x, y, 0., x+t, y+t, h, bottom=True)
    for z in (h*.52, h-t):
        for x in (-w/2, w/2-t):
            box(frame, x, -d/2, z, x+t, d/2, z+t, bottom=True)
        for y in (-d/2, d/2-t):
            box(frame, -w/2, y, z, w/2, y+t, z+t, bottom=True)
    return {'frame': frame}

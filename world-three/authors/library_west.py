"""West front of the Xianlin library, +X east, +Y north, Z above seat.

Only the west ends are dressed. For the measured inputs and the distinction
between the projected glazing line and the returns see review/library-west.md.
"""


def _cheek(crown, boundary, side):
    """Keep the masonry bookends, not a solid wall in front of the shade fins."""
    ring, = crown["footprint_enu"]
    cut = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        inside = side * (a[1] - boundary) >= 0
        if inside:
            cut.append(a)
        if inside != (side * (b[1] - boundary) >= 0):
            t = (boundary - a[1]) / (b[1] - a[1])
            cut.append([a[0] + t * (b[0] - a[0]), boundary, a[2]])
    return {**crown, "footprint_enu": [cut]}


def _curtain(fabric, forms, bounds, record, transition):
    """One recessed 14 × 9 wall, vertical bookends and three open head bays."""
    p = record["terraced_atrium"]
    glass, crown = forms[p["atrium"]], forms[p["crown"]]
    gx, south, _, north = bounds(glass)
    cx, left, _, right = bounds(crown)
    head = crown["top_m"]
    sill = glass["top_m"]
    mid = (south + north) / 2
    width = north - south
    if transition["threshold_form"] != p["atrium"] or transition["facing"] != "W":
        raise ValueError("Expected west library threshold at the curtain")
    landing = transition["count"] * transition["rise_m"]
    wall, box = record["wall"], fabric.box
    for boundary, side in ((south, -1), (north, 1)):
        fabric.shell(_cheek(crown, boundary, side), wall)

    # Smooth backing over the saw-toothed plan survey. Its plane is still
    # 2.37 m behind the two stone-framed bookends. The mullions have depth.
    columns, rows = p["glass_grid"]
    pitch, rise = width / columns, sill / rows
    box("glass-blue", gx-.025, south, 0, gx+.02, north, sill)
    for i in range(columns+1):
        y = south + i*pitch
        box("paint-navy", gx-.123, y-.041, 0, gx-.025, y+.041, sill)
    for i in range(rows+1):
        z = rise*i
        box("paint-navy", gx-.097, south, max(0, z-.044), gx-.025, north, z+.044)
    for col, row in p["opening_lights"]:
        y, z = south + col*pitch, row*rise
        box("glass-dark", gx-.093, y+.042, z+.85, gx-.025, y+pitch-.042, z+.944)
    # A dark door reveal above the landing; no raised sill, no new collision.
    a, b = mid - p["door_width_m"]/2, mid + p["door_width_m"]/2
    box("glass-dark", gx-.15, a, landing, gx-.025, b, landing+3.05)
    for y in (a, b):
        box("alu-grey", gx-.24, y-.08, landing, gx-.15, y+.08, landing+3.05)
    box("alu-grey", gx-.24, a-.08, landing+3.05, gx-.025, b+.08, landing+3.19)

    # Behind the open upper comb the wall steps back; the high cap is form
    # 77. Model only its cantilever, not a second full slab over that cap.
    fins = p["fin_count"]
    if fins < 3 or fins % 3:
        raise ValueError("Crown supports must partition into three bays")
    cap = forms[p["crown_cap"]]["top_m"]
    depth = p["wing_louvre_depth_m"]
    box(wall, cx-depth, left-depth, head-.24, cx+.025, right+depth, cap)
    box("paint-navy", gx-.085, south, sill, gx+.03, north, head)
    for i in range(fins):
        z = sill + (head-sill)*(i+.5)/fins
        box("stone-dark-grey", gx-.59, south, z-.068, gx-.085, north, z+.068)
    for i in range(1, fins):
        y = south + width*i/fins
        box(wall, cx, y-.145, head-.23, gx, y+.145, head+.02)
        if i % (fins//3) == 0:
            box(wall, cx+.09, y-.148, sill, gx-.085, y+.148, head-.23)
        else:
            box("alu-grey", gx-.63, y-.032, sill, gx-.59, y+.032, head-.23)

    # Plain unlettered proxies: three square volumes above, seven smaller
    # uprights on the canopy beam below. No fonts, outlines, decals or photos.
    for i in range(3):
        y = south + width*(i+.5)/3
        z = (sill+head)/2
        box(wall, gx-.94, y-1.28, z-1.31, gx-.59, y+1.28, z+1.31)
    beam = forms[p["canopy"]]
    front = bounds(beam)[0] + .35
    cap_z = forms["form/仙林/图书馆/62"]["top_m"]
    for i in range(-3, 4):
        y = mid + i*width/18
        box(wall, front-.09, y-.36, cap_z, front+.09, y+.36, cap_z+1.18)

    # Narrow vertical stair lights are confined to these two piers; paired
    # slots on the low wings must not continue through the dark roof ribbons.
    for y in ((left+south)/2, (north+right)/2):
        for low, high in ((1.6, head/2-.5), (head/2+.5, head-1.38)):
            box("glass-dark", cx-.062, y-1.11, low, cx+.018, y+1.11, high)
            for offset in (-.39, .39):
                box("alu-grey", cx-.157, y+offset-.039, low, cx-.062, y+offset+.039, high)
            for step in (1, 2):
                z = low + (high-low)*step/3
                box("concrete-light", cx-.104, y-1.11, z-.127, cx-.062, y+1.11, z+.127)


def _ribbon(box, plane, low, high, top, pitch, depth, wall):
    """Nose, full-height glazed ribbon with horizontal shades, and lip."""
    base, head = top-2.81, top-.43
    box(wall, plane-.23, low, base-.26, plane+.08, high, base)
    box("glass-dark", plane-.21, low, base, plane+.04, high, head)
    for i in range(1, 5):
        z = base + i*(head-base)/5
        box("stone-dark-grey", plane-.42, low, z-.052, plane-.21, high, z+.052)
    for i in range(round((high-low)/pitch)+1):
        y = min(high, low+i*pitch)
        box("paint-navy", plane-.46, y-.062, base, plane-.21, y+.062, head)
    box(wall, plane-depth, low-.46, head, plane+.05, high+.46, top+.22)


def _wings(fabric, spec, form, bounds, record):
    """Restore the omitted north wing and set the high runs behind the low ones."""
    box = fabric.box
    p, wall, module = record["terraced_atrium"], record["wall"], record["facades"][0]
    depth = p["wing_louvre_depth_m"]
    pitch = module["bay_m"]
    crown = spec["forms"][p["crown"]]
    _, left, _, right = bounds(crown)
    # Preserve the authored SW corner and both south-facing returns. The NW
    # wing has the same window rhythm but its own footprint and cap.
    for n in (47, 64, 50, 67):
        fabric.shell(form(n), wall)
    x, a, _, b = bounds(form(47))
    h = form(64)["top_m"]
    end = h - spec["corner"]["drop_m"]
    bays = spec["corner"]["bays"][1]
    for i in range(bays):
        y = a + (i+.5)*(b-a)/bays
        for z, Z in ((1.55, end-3.26), (end-2.4, end-.62), (end, h-.62)):
            box("glass-dark", x-.067, y-.44, z, x+.015, y+.44, Z)
            box("alu-grey", x-.128, y-.44, (z+Z)/2-.048, x-.067, y+.44, (z+Z)/2+.048)
    depth_low = spec["corner"]["depth_m"]
    for z in (end, h):
        box(wall, x-depth_low, a, z-.62, x+.04, b+depth_low, z)
    box(wall, x-depth_low, a-.29, 0, x+.04, a+.65, h)
    box("granite-grey", x-.16, a+.65, 0, x+.04, b, 1.55)

    # At each end a narrow upper gallery projects in front of the set-back
    # wing. The only long blue glass return from the old study is at #53:
    # the western face here is actually a stone clerestory under a louvre.
    # Use the west end of the existing glass return on the south; on the
    # north read the rear step of the second shell beyond the low wing.
    for side, wing_id, low_id, cap_id, rim_id in ((-1, 49, 46, 63, 53),
                                                    (1, 50, 47, 64, 52)):
        wing = form(wing_id)
        low_wing = form(low_id)
        plane = bounds(wing)[0]
        inner = left if side < 0 else right
        split = bounds(low_wing)[3 if side < 0 else 1]
        outer = bounds(low_wing)[1 if side < 0 else 3]
        top = wing["top_m"]
        u, v = sorted((inner, split))
        A, B = sorted((split, outer))
        rim = form(rim_id)
        rear = rim if side < 0 else wing
        back = min(x for x, y, _ in rear["footprint_enu"][0]
                   if A+.2 < y < B-.2 and (side < 0 or x > bounds(low_wing)[2]))
        roof = rim["top_m"]
        z0 = form(cap_id)["top_m"]
        # Coat only the exposed upper 8 m, not the original glass on the
        # south turn. Narrow light pairs echo the central gallery slots.
        box(wall, back-.16, A, z0, back+.06, B, roof-2.81)
        box(wall, plane-.16, u, 0, plane+.05, v, top-2.81)
        for start, stop, x, z, Z in ((u, v, plane, 1.22, top-2.81),
                                    (A, B, back, z0+.47, roof-2.81)):
            count = max(1, round((stop-start-2*module["margin_m"])/pitch))
            bay = (stop-start-2*module["margin_m"])/count
            radius = module["floors"]["all"]["A"][0]["w_m"]*.5
            for i in range(count):
                y = start + module["margin_m"] + (i+.5)*bay
                box("glass-dark", x-.203, y-radius, z, x-.16, y+radius, Z-1.38)
                box(wall, x-.285, y-.081, z, x-.203, y+.081, Z-1.38)
                for k in range(1, 4):
                    line = (top-4.19) - spec["building"]["storey_heights_m"][-1]*k
                    if z < line < Z-1.56:
                        box(wall, x-.259, y-radius, line-.33, x-.203, y+radius, line+.33)
                box(wall, x-.287, y-radius, Z-2.06, x-.203, y+radius, Z-1.85)
        _ribbon(box, plane, u, v, top, pitch, depth, wall)
        _ribbon(box, back, A, B, roof, pitch, depth, wall)


def build_west(fabric, spec, form, bounds, record, transition):
    _curtain(fabric, spec["forms"], bounds, record, transition)
    _wings(fabric, spec, form, bounds, record)

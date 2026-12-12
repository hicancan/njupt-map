"""Compile local indoor furniture into the ordinary landmark mesh/collision pass."""
from collections import defaultdict
import json
import math
import numpy as np
from PIL import Image, ImageColor
from shapely.geometry import LineString, Polygon, box

from src.map.dining_halls import dining_halls
from .format import MISSING, read_planes
from .grid import Grid
from .interiors import reserve_hosts
from .landmarks import anchors, write_obj


def body_cells(hall, floor):
    """Outward voxel-local envelopes, clipped at one metre. Never a full cube per chair."""
    depth, clear_radius = hall.aisle
    if min(depth, clear_radius) <= 0:
        raise ValueError(f"{hall.entrance}: invalid dining aisle dimensions")
    centre = LineString([hall.plan(0,0), hall.plan(0,depth)])
    cells = defaultdict(list)
    for polygon, height in hall.obstacles:
        left, bottom, right, top = polygon.bounds
        for x in range(math.floor(left),math.ceil(right)):
            for z in range(math.floor(bottom),math.ceil(top)):
                hit = polygon.intersection(box(x,z,x+1,z+1))
                if hit.area < .0001:
                    continue
                a,b,c,d = hit.bounds
                # Test exported, axis-aligned cells, not only the slimmer rotated furniture.
                if centre.distance(box(a,b,c,d)) < clear_radius+.0001:
                    raise ValueError(f"{hall.entrance}: blocked dining aisle near {(x,z)}")
                for level in range(math.ceil(height)):
                    key = x,floor+1+level,z
                    bounds = [a-x-.5,-.5,b-z-.5,c-x-.5,min(1,height-level)-.5,d-z-.5]
                    cells[key].append([round(q,4) for q in bounds])
    return {k: rows[0] if len(rows)==1 else rows for k,rows in cells.items()}


def hall_portal(hall, header, fields, base, reserved, occupied, floor, finished):
    """Open only the existing mapped wall below its second slab.

    Door height in the shell is two metres; 0.5 m of exterior steps would
    leave the player 1.5 m to squeeze through. Split the drop at the reveal.
    """
    x, z = map(math.floor, hall.origin)
    owner = header["building_ids"].index(hall.building)
    width, head = hall.opening_m
    if [x, z] not in header["doors"] or not 1 <= width <= 2*hall.aisle[1]:
        raise ValueError(f"{hall.entrance}: not a mapped door or wider than the aisle")
    if not 2.3 <= head <= 3:
        raise ValueError(f"{hall.entrance}: invalid portal headroom")
    apron = finished.get((x,z))
    if apron is None or not 0 <= apron - (floor + .5) <= min(.5, 3 - head):
        raise ValueError(f"{hall.entrance}: unsupported landing or inadequate door clearance")
    # Constrain the pass to the two leaves of the named door, not the whole wall.
    mouth = Polygon([hall.plan(i*width/2, d) for i,d in ((-1,-1),(1,-1),(1,1),(-1,1))])
    out = []
    for cx in range(x-1, x+2):
        for cz in range(z-1, z+2):
            j, i = cz - header["z0"], cx - header["x0"]
            if not 1 <= j < header["h"]-1 or not 1 <= i < header["w"]-1:
                raise ValueError(f"{hall.entrance}: door at raster boundary")
            if fields["building"][j,i] != owner or not box(cx,cz,cx+1,cz+1).intersects(mouth):
                continue
            if all(fields["building"][jj,ii] == owner for jj,ii in
                   ((j,i+1),(j,i-1),(j+1,i),(j-1,i))):
                continue
            if (fields["water"][j,i] != MISSING or fields["ground"][j,i] != floor-1
                    or base[j,i] > floor or fields["top"][j,i] <= floor+4
                    or any(reserved((cx,y,cz)) or (cx,y,cz) in occupied
                           for y in range(floor+1, floor+4))):
                raise ValueError(f"{hall.entrance}: wet, occupied or unsupported reveal")
            out.append([cx, cz, owner, (apron - floor - .5) / 2])
    if not out:
        raise ValueError(f"{hall.entrance}: no exterior reveal")
    return out


def add_halls(root, mod, header, interior):
    colours, halls = dining_halls(root, header["origin_easting_northing"])
    if not halls:
        return
    scene = json.loads((mod/"landmarks.json").read_bytes())
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    planes = read_planes(mod/"campus.bin",grid.width,grid.height)
    base, reserved = reserve_hosts(mod,interior,grid,planes["base"])
    occupied = {tuple(p["pos"]) for item in scene["subjects"] for p in item["parts"]}
    occupied.update(tuple(p) for field in ("solid","covered") for p in scene.get(field,()))
    occupied.update(tuple(k) for k,_ in scene.get("shaped",()))
    palette = sorted(colours)
    tex = "campus_dining_hall.png"
    image = Image.new("RGBA",(16*len(palette),16))
    for i,key in enumerate(palette):
        image.paste((*ImageColor.getrgb(colours[key]), 58 if key=="pane" else 255),
                    (16*i,0,16*i+16,16))
    image.save(mod/"textures"/tex)
    finish = json.loads((mod/"finished.json").read_bytes())
    finished = {(x,z): y-.5+finish["nodes"][node][1]/8 for x,z,y,node in finish["columns"]}
    for hall_index,hall in enumerate(halls):
        index = header["building_ids"].index(hall.building)
        # Match the game's exterior generator: the first slab is at ground + 1.
        levels = np.unique(planes["ground"][planes["building"] == index])
        if len(levels) != 1:
            raise ValueError(f"{hall.entrance}: no level entrance floor")
        floor = int(levels[0])+1

        def available(pos):
            x,y,z = pos
            i,j = x-grid.x0,z-grid.z0
            if not (0<i<grid.width-1 and 0<j<grid.height-1 and floor<y<floor+4):
                return False
            for u,v in ((j,i),(j,i+1),(j,i-1),(j+1,i),(j-1,i)):
                if (planes["building"][u,v]!=index or planes["ground"][u,v]!=floor-1
                        or base[u,v]>floor or planes["top"][u,v]<=floor+4):
                    return False
            return pos not in occupied and not reserved(pos)

        reveal = hall_portal(hall, header, planes, base, reserved, occupied, floor, finished)
        scene.setdefault("entry_reveals", []).extend(reveal)
        cells = body_cells(hall,floor)
        for pos,bounds in sorted(cells.items()):
            if not available(pos):
                raise ValueError(f"dining furniture touches occupied cell {pos}")
            scene.setdefault("shaped",[]).append([list(pos),bounds])
        buckets = defaultdict(lambda: defaultdict(list))
        for material,corners,light in hall.elements:
            xyz = corners+np.array([-.5,-.5,floor+.5])
            e,n,u = xyz.mean(axis=0)
            # Keep lamps as separate light sources; keep translucent panes out of opaque buffers.
            key = (e,n) if light==14 else (math.floor(e/4),math.floor(n/4))
            groups = buckets[light,material=="pane",key]
            for a,b,c,d in ((0,2,3,1),(4,5,7,6),(0,1,5,4),(2,6,7,3),(0,4,6,2),(1,3,7,5)):
                groups[material].extend((xyz[[a,b,c]],xyz[[a,c,d]]))
        parts = []
        for (light,alpha,_),groups in sorted(buckets.items()):
            centre = np.concatenate([t for rows in groups.values() for t in rows]).mean(axis=0)
            host = next((p for p in anchors(*centre) if available(p)),None)
            if not host:
                raise ValueError(f"no safe interior mount at {centre}")
            occupied.add(host)
            name = f"campus_dining_{hall_index:02}_{len(parts):03}"
            triangles = write_obj(mod/"models"/(name+".obj"),groups,host,palette)
            parts.append(dict(model=name,pos=list(host),triangles=triangles,light=light,blend=alpha))
        occupied.update(cells)
        scene["subjects"].append(dict(subject="hall/"+hall.entrance, parts=parts, texture=tex))
    (mod/"landmarks.json").write_text(json.dumps(scene,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")

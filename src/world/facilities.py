"""Sparse outdoor details: metre-addressed cells with 0.25 m non-colliding paint."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math

import numpy as np
from PIL import Image, ImageColor
from shapely import contains_xy, line_merge, union_all
from shapely.geometry import LineString, Point
from shapely.ops import substring
from twinview_compile import forecourt, site_furniture, sports
from twinview_compile.ground_life import at

from src.map.authored import project_local
from src.map.road_markings import paint_rgb


def lines(geometry):
    if geometry.geom_type == "LineString":
        if not geometry.is_empty:
            yield geometry
    elif hasattr(geometry, "geoms"):
        for child in geometry.geoms:
            yield from lines(child)


def paint_cells(poly, grid):
    """Rasterize within a geometry's bounds; bit 4*v+u maps to +east/+north."""
    if poly.is_empty:
        return
    if hasattr(poly, "geoms"):
        for part in poly.geoms:
            yield from paint_cells(part, grid)
        return
    a, b, c, d = poly.bounds
    x0, z0 = max(grid.x0, math.floor(a)), max(grid.z0, math.floor(b))
    x1, z1 = min(grid.x0 + grid.width, math.ceil(c)), min(grid.z0 + grid.height, math.ceil(d))
    if x1 <= x0 or z1 <= z0:
        return
    xs = x0 + (np.arange((x1-x0)*4) + 0.5)/4
    zs = z0 + (np.arange((z1-z0)*4) + 0.5)/4
    hit = contains_xy(poly, xs[None, :], zs[:, None]).reshape(z1-z0, 4, x1-x0, 4)
    masks = np.zeros((z1-z0, x1-x0), dtype=np.uint16)
    for v in range(4):
        for u in range(4):
            masks |= hit[:, v, :, u].astype(np.uint16) << (4*v+u)
    for j, i in zip(*masks.nonzero()):
        yield x0+int(i), z0+int(j), int(masks[j, i])


def observed_crossings(spec, anchors):
    """Original paint geometry; metre offsets are east/north from an authored place.

    The first and last stations delimit stripe *centres*. An optional normalized
    station series preserves observed phase without baking in a list of meshes.
    Raster and Luanti still decide where ink can be drawn, never collision.
    """
    for entry in spec["crossings"]:
        centre = anchors[entry["anchor"]]
        start, end = (np.array([centre.x, centre.y]) + offset for offset in entry["ends_m"])
        axis = end - start
        stations = np.asarray(entry["fraction"], dtype=float)
        width, depth = entry["span_m"], entry["paint_m"]
        if (len(stations) < 2 or stations[0] != 0 or stations[-1] != 1
                or not np.isfinite(stations).all() or not (np.diff(stations) > 0).all()
                or not (0 < depth < width) or not np.linalg.norm(axis) > 0):
            raise ValueError("invalid observed crossing dimensions or stations")
        side = np.array([-axis[1], axis[0]]) / np.linalg.norm(axis) * width / 2
        for t in stations:
            point = start + t * axis
            yield LineString([point - side, point + side]).buffer(depth / 2, cap_style="flat")


def fixture_models(root, mod, used):
    """Compile only the shared templates actually instanced, not a mesh per bicycle."""
    from .landmarks import write_obj
    from twinview_compile.sports_components import basket_goal

    vocab=root / "twin/vocabulary"
    components=json.loads((vocab/"components.json").read_bytes())
    materials=json.loads((vocab/"materials.json").read_bytes())
    palette=sorted({mat for _, (key, _) in used.items()
                    for mat in components[key]["materials"].values()})
    if not palette:
        return
    atlas=Image.new("RGB",(16*len(palette),16))
    for i,key in enumerate(palette):
        atlas.paste(ImageColor.getrgb(materials[key]["base_color"]),(16*i,0,16*i+16,16))
    atlas.save(mod/"textures/campus_fac_palette.png")
    models=mod/"models";models.mkdir(exist_ok=True)
    for name,(key,sector) in used.items():
        template=components[key]
        geometry={"parked_cycle":site_furniture.parked_cycle,
                  "basket_goal":basket_goal}[template["generator"]](template["defaults"])
        a=sector*math.pi/4
        rot=np.array([[math.cos(a),math.sin(a),0],[-math.sin(a),math.cos(a),0],[0,0,1]])
        rows={template["materials"][slot]:(np.asarray(p.positions)@rot).reshape(-1,3,3)
              for slot,p in geometry.items()}
        # Anchor is the node immediately above ground; its lower face is ground level.
        write_obj(models/("campus_fac_"+name+".obj"),rows,(0,.5,0),palette)


def build_facilities(root, mod, layers, origin, grid, ground, surf, bld):
    from shapely.geometry import shape

    folder = root / "twin/landscape"
    read = lambda name: json.loads((folder / (name + ".json")).read_text("utf8"))
    rules = read("ground")
    @lru_cache(maxsize=None)
    def local(g):
        return project_local(g, origin)

    ways = {f["properties"]["id"]: (f["properties"]["kind"], local(shape(f["geometry"])))
            for f in layers["ways"] if f.get("geometry")}
    campus = local(shape(layers["campuses"][0]["geometry"]))
    rows, masks, raw = {}, defaultdict(int), Counter()
    eligible = (bld == 0) & (surf != 7)

    def pos(x, z):
        i, j = x-grid.x0, z-grid.z0
        return (j, i) if 0 <= i < grid.width and 0 <= j < grid.height and eligible[j, i] else None

    def stroke(poly, accepted, kind, extra_width=0.):
        if extra_width:
            poly = poly.buffer(extra_width, quad_segs=2)
        for x, z, mask in paint_cells(poly, grid):
            ji = pos(x, z)
            if ji is not None and int(surf[ji]) in accepted:
                masks[x, z] |= mask
                raw[kind] += 1

    def prop(x, z, name, lo=1, hi=1, allowed=(0,1,2,3,4,5,6)):
        x, z = math.floor(x), math.floor(z)
        ji = pos(x, z)
        if ji is None or int(surf[ji]) not in allowed:
            return False
        g = int(np.rint(ground[ji]))
        for y in range(g+lo, g+hi+1):
            rows.setdefault((x,y,z), name)
        return True

    # Join segmented ways before assigning a dash phase. Crossing direction is
    # the walking axis, so each stripe extends across that axis, not along it.
    for k, group in (("centre", ("tertiary","secondary")), ("crossing", ("crossing",))):
        geom = line_merge(union_all([g for kind,g in ways.values() if kind in group]).intersection(campus))
        for line in lines(geom):
            if k == "centre":
                for t in range(0, math.ceil(line.length), 9):
                    segment = substring(line, t, min(t+3, line.length))
                    stroke(segment.buffer(.14, cap_style="flat"), {4}, k)
            else:
                start = min(.32, line.length / 2)
                for t in np.arange(start, line.length, 1.45):
                    p1, _ = at(line,t,-1.45); p2, _ = at(line,t,1.45)
                    stroke(LineString([p1,p2]).buffer(.22,cap_style="flat"), {4}, k)

    # Independently registered street paint can fall outside the campus boundary
    # (the south entrance meets the municipal road). Do not generalize nearby
    # dashed centrelines or drop the asphalt/building/water eligibility checks.
    observed = read("road-markings")
    anchors = {f["properties"]["id"]: local(shape(f["geometry"])) for f in layers["places"]
               if f["geometry"] and f["geometry"]["type"] == "Point"}
    for poly in observed_crossings(observed, anchors):
        stroke(poly, {4}, "observed_crossing")

    sport = sports.layout(layers, local, rules, read("sports"))
    for material, polygon, _ in sport.faces:
        if material in ("sport-chalk", "sport-lane"):
            stroke(polygon, {0,1,2,3}, "sports", .07)
    used_models={}
    def model(item, tag):
        sector = round(item.yaw/(math.pi/4))%8
        name = tag+"_"+str(sector)
        if prop(item.x,item.y,name):
            used_models[name]=(item.component,sector)

    for item in sport.items:
        name = item.component
        x,z = item.x,item.y
        if name == "court-light":
            prop(x,z,"post",1,7); prop(x,z,"light",8,8)
        elif name == "basket-goal":
            model(item,"basket")
        elif name in ("football-goal", "court-net"):
            # Goals span local X; court nets span local Y.
            w = item.params.get("w_m",7.32); h = max(1, round(item.params.get("h_m",2.44)))
            yaw = item.yaw + (math.pi/2 if name == "court-net" else 0)
            dx,dz = math.cos(yaw),math.sin(yaw)
            for sign in (-1,1):
                prop(x+sign*w/2*dx,z+sign*w/2*dz,"frame",1,h)
            for t in np.linspace(-w/2,w/2,math.ceil(w*2)+1):
                prop(x+t*dx,z+t*dz,"net" if name=="court-net" else "bar",h,h)

    fixtures = read("site-furniture"); plazas=read("forecourts")
    plaza, _ = forecourt.layout(layers,local,plazas,rules)
    # Glyphs/signs are owned by the landmark stage.
    parking = [{k:v for k,v in entry.items() if k!="letter_sign"} for entry in fixtures]
    faces, cycles = site_furniture.layout(layers,local,rules,plazas,plaza,parking)
    for material, polygon, _ in faces:
        if material in ("tile-white","paint-grey"):
            stroke(polygon,{0,1,2,3,4,5},"parking",.07)
    for item in cycles:
        model(item,"cycle_muted" if item.component.endswith("-muted") else "cycle_cyan")

    # If stage 4 is present, its retained trunks exclude lamp placements.
    tree_file = mod / "vegetation.json"
    trunks = (set((a[0], a[2]) for a in json.loads(tree_file.read_bytes())["anchors"])
              if tree_file.exists() else set())
    for run in read("ground-life")["lamps"]:
        _,line=ways[run["way"]]
        limit=min(line.length,run.get("until_m", line.length))
        for d in range(7,round(limit)-3,run["step_m"]):
            for off in (2.15,3.30,4.05,5.1):
                p,_=at(line,d,off*run["side"])
                if any((math.floor(p.x)+dx, math.floor(p.y)+dz) in trunks
                       for dx,dz in ((0,0),(-1,0),(1,0),(0,-1),(0,1))):
                    continue
                if campus.covers(p) and prop(p.x,p.y,"post",1,4,(0,1,2,3,5)):
                    prop(p.x,p.y,"light",5,5)
                    raw["road_lamps"] += 1
                    break
    for (x,z),mask in masks.items():
        j,i = pos(x,z)
        rows.setdefault((x,int(np.rint(ground[j,i]))+1,z),f"ink_{mask:04x}")

    names=sorted(set(rows.values()))
    index={name:i+1 for i,name in enumerate(names)}
    tiles=defaultdict(list)
    for (x,y,z),name in sorted(rows.items()):
        tiles[f"{x//16},{z//16}"].append((x,y,z,index[name]))
    result={"version":1,"tile_m":16,"names":names,"tiles":tiles,
            "source_hits":dict(sorted(raw.items())),"counts":dict(sorted(Counter(
                "ink" if n.startswith("ink_") else n for n in rows.values()).items()))}
    (mod/"facilities.json").write_text(json.dumps(result,separators=(",",":"))+"\n",encoding="utf8")
    textures=mod/"textures"; textures.mkdir(exist_ok=True)
    for key,rgb in {"ink":paint_rgb(root),"metal":"#54636b","frame":"#d5dadd",
                    "glow":"#ffebbb","basket":"#d4884c","cycle":"#478388"}.items():
        Image.new("RGB",(8,8),rgb).save(textures/f"campus_fac_{key}.png")
    fixture_models(root,mod,used_models)
    return result

"""Finish only the dry asphalt supporting an authored painted crosswalk."""
import json
import math

import numpy as np
from PIL import Image, ImageColor
from shapely import contains_xy, union_all
from shapely.geometry import box, shape

from src.map.authored import load_layers, project_local
from src.map.road_markings import PAINT, authored_crossings
from .columns import terrain
from .format import MISSING, SURFACES, read_planes
from .grade_seams import envelope, neighbours
from .grid import Grid

UNITS = 8
MAX_EDGE = 3   # globally at snapped fixed boundaries; separately verify swept route
INK_SAMPLES = 8


def settled_tops(cells, surface, asphalt, target, approach=()):
    """Nearest raw grade under immutable outside anchors and strict dry edge bounds.

    Grade is in eighth-metres. The min/max Lipschitz envelopes include every
    lateral edge, not just the decorative centreline.
    """
    if not cells:
        raise ValueError("marking has no dry asphalt domain")
    def road_edge(p,n):
        return 1 if p in approach and n in approach else MAX_EDGE

    seeds = []
    for p in cells:
        old = surface(p)
        for n in neighbours(*p):
            if n not in cells:
                other = surface(n)
                edge = road_edge(p,n) if asphalt(n) else max(MAX_EDGE, abs(old-other))
                seeds.append((p, other, edge, n))
    hi, _ = envelope(cells, [(p,h+d,n) for p,h,d,n in seeds], 1, MAX_EDGE, edge_cost=road_edge)
    lo, _ = envelope(cells, [(p,h-d,n) for p,h,d,n in seeds], -1, MAX_EDGE, edge_cost=road_edge)
    if len(lo)!=len(cells) or any(lo[p]>hi[p] for p in cells):
        raise ValueError("crossing support cannot join its unchanged outside grade")
    tops = {p: max(lo[p],min(hi[p],target(p))) for p in cells}
    for p,h in tops.items():
        for n in neighbours(*p):
            ny = tops.get(n, surface(n))
            allowed = road_edge(p,n) if asphalt(n) else max(MAX_EDGE, abs(surface(p)-surface(n)))
            if abs(h-ny)>allowed:
                raise ValueError("crossing creates a new abrupt edge")
    return tops


def settle_dry_join(cells, before, target, limit):
    """Join two already dry hosts against unchanged surrounding elevations.

    All support is one eighth-metre heightfield and satisfies a one-tick
    boundary and within-zone limit. Output never changes surface ownership.
    """
    seeds=[]
    for p in cells:
        h=before(p)
        seeds.append((p,h,limit(p),p))
        for n in neighbours(*p):
            if n not in cells:
                seeds.append((p,before(n),1,n))
    hi,_=envelope(cells,[(p,h+d,n) for p,h,d,n in seeds],1,1)
    lo,_=envelope(cells,[(p,h-d,n) for p,h,d,n in seeds],-1,1)
    if any(lo[p]>hi[p] for p in cells):
        raise ValueError("dry join cannot meet unchanged grade at one-eighth metre")
    out={p:max(lo[p],min(hi[p],target(p))) for p in cells}
    if any(abs(h-out.get(n,before(n)))>1 for p,h in out.items() for n in neighbours(*p)):
        raise ValueError("dry join target causes an abrupt edge")
    return out


def ink_mask(stripe, x, z):
    samples = (np.arange(INK_SAMPLES)+.5)/INK_SAMPLES
    inside = contains_xy(stripe, x+samples[None,:], z+samples[:,None])
    return sum(1<<bit for bit,v in enumerate(inside.reshape(-1)) if v)


def ink_tile(base, mask, rgb):
    img = base.copy()
    step = img.width//INK_SAMPLES
    assert img.width == img.height == step*INK_SAMPLES
    for bit in range(INK_SAMPLES**2):
        if mask & 1<<bit:
            z,x=divmod(bit,INK_SAMPLES)
            y=INK_SAMPLES-1-z
            img.paste(rgb, (x*step,y*step,(x+1)*step,(y+1)*step))
    return img


def finish_marked_roads(root, mod, header):
    if not (root/"twin/landscape/road-markings.json").is_file():
        return
    path = mod/"finished.json"
    layers = load_layers(root,names=("campuses","terrain","places","ways"))
    o = header["origin_easting_northing"]
    local = lambda geom: project_local(geom,o)
    specs = list(authored_crossings(root,layers,local))
    if not specs:
        return
    existing = json.loads(path.read_bytes())
    g = Grid(header["x0"],header["z0"],header["w"],header["h"])
    fields = read_planes(mod/"campus.bin",g.width,g.height)
    def idx(p):
        x,z=p
        if not (g.x0<=x<g.x0+g.width and g.z0<=z<g.z0+g.height):
            raise ValueError("crossing touches unloaded grade boundary")
        return z-g.z0,x-g.x0
    road,grass = (SURFACES.index(k) for k in ("asphalt","grass"))
    def asphalt(p):
        j,i=idx(p)
        return (fields["water"][j,i]==MISSING and fields["building"][j,i]==0 and fields["surf"][j,i]==road)
    def surface(p):
        return int(fields["ground"][idx(p)])*8+4
    raw,_,_=terrain(layers,g,lambda f:local(shape(f["geometry"])))
    mats=json.loads((mod/"materials.json").read_bytes())
    texture=mats["materials"][mats["ground"]["asphalt"]]["texture"]
    pigment=json.loads((root/"twin/vocabulary/materials.json").read_bytes())[PAINT]["base_color"]
    rgb=ImageColor.getrgb(pigment)
    with Image.open(mod/"textures"/texture) as f:
        blank=Image.new("RGBA", f.size)
    landmarks=json.loads((mod/"landmarks.json").read_bytes())
    blocked={(r[0],r[2]) for r in landmarks["solid"]+landmarks.get("covered",[])}
    blocked.update((r[0],r[2]) for r,_ in landmarks.get("shaped",[]))
    blocked.update((p["pos"][0],p["pos"][2]) for s in landmarks["subjects"] for p in s["parts"])
    blocked.update((x,z) for x,_,z,*_ in json.loads((mod/"vegetation.json").read_bytes())["anchors"])
    blocked.update((x,z) for x,z,_,_ in existing["columns"])
    ways={f["properties"]["id"]:(f["properties"]["kind"],local(shape(f["geometry"])))
          for f in layers["ways"] if f["geometry"]}
    road_rules=json.loads((root/"twin/landscape/ground.json").read_bytes())["ways"]
    protected = None
    if any(spec.grade_join is not None for spec in specs):
        reserves = load_layers(root,names=("greens","waters","sports","buildings"))
        protected = union_all([local(shape(f["geometry"])) for rows in reserves.values()
                               for f in rows if f["geometry"]])
    for item in specs:
        domain=item.axis.buffer(item.grade_radius)
        m=g.mask(domain)
        cells={(int(i)+g.x0,int(j)+g.z0):0 for j,i in zip(*np.nonzero(m),strict=True)
               if asphalt((i+g.x0,j+g.z0))}
        if any(p in blocked for p in cells):
            raise ValueError(f"{item.key}: marked road overlaps earlier finished ground or structure")
        ties=[]
        for key in item.joins:
            kind, way = ways[key]
            rule=road_rules[kind]
            if rule["material"]!="asphalt" or not way.intersects(domain):
                raise ValueError(f"{item.key}: approach {key} is not a current authored road tie")
            ties.append(way.buffer(min(1.5, rule["width_m"]/2), cap_style="flat"))
        actual_width=g.mask(union_all(ties).intersection(domain.buffer(2)))
        approach={(int(i)+g.x0,int(j)+g.z0) for j,i in zip(*np.nonzero(actual_width),strict=True)}
        tops=settled_tops(cells,surface,asphalt,
                          lambda p:int(round((raw[idx(p)]+.5)*8)),approach)
        if item.grade_join is not None:
            m=g.mask(item.grade_join)
            join={(int(i)+g.x0,int(j)+g.z0):0 for j,i in zip(*np.nonzero(m),strict=True)}
            for x,z in join:
                p=x,z
                j,i=idx(p)
                square=box(x,z,x+1,z+1)
                if (p in blocked or not item.grade_join.buffer(1e-5).covers(square) or
                        protected.intersects(square) or fields["water"][j,i]!=MISSING or
                        fields["building"][j,i] or fields["surf"][j,i] not in (grass,road)):
                    raise ValueError(f"{item.key}: dry join has a protected/unsupported cell {p}")
            if not join or not (set(join)&set(cells)):
                raise ValueError(f"{item.key}: dry join has no existing asphalt tie")
            make_target=lambda p:int(round((raw[idx(p)]+.5)*8))
            before=lambda p:tops.get(p,surface(p))
            updated=settle_dry_join(join,before,make_target,lambda p:1 if asphalt(p) else 2)
            tops.update(updated)
        paint={}
        for bar in item.stripes if item.publish_paint else ():
            x0,z0,x1,z1=bar.bounds
            hit=False
            for x in range(math.floor(x0),math.ceil(x1)):
                for z in range(math.floor(z0),math.ceil(z1)):
                    p=x,z
                    if p in cells and (mask:=ink_mask(bar,x,z)):
                        paint[p]=paint.get(p,0)|mask
                        hit=True
            if not hit:
                raise ValueError(f"{item.key}: an observed stripe has no packed dry asphalt")
        for (x,z),top in sorted(tops.items()):
            p=x,z
            mask=paint.get(p,0)
            if top==surface(p) and not mask:
                continue
            y,cap=(top-5)//8+1,(top-5)%8+1
            material=int(fields["surf"][idx(p)])
            key=f"fgr_{material}_{cap}_{mask:016x}" if mask else f"fgr_{material}_{cap}_0000"
            decal=f"campus_road_paint_{mask:016x}.png" if mask else texture
            if mask and not (mod/"textures"/decal).exists():
                ink_tile(blank,mask,(*rgb,255)).save(mod/"textures"/decal)
            # Indexed paints share the original asphalt and do not replicate its
            # entire procedural texture for every 8×8 mask.
            top_tile=f"{texture}^{decal}" if mask else texture
            if material == grass:
                existing["nodes"][key]=[grass,cap,"default_dirt.png^default_grass_side.png",
                                        "default_grass.png","default_dirt.png"]
            else:
                existing["nodes"][key]=[road,cap,texture,top_tile]
            existing["columns"].append([x,z,y,key])
            blocked.add(p)
    existing["columns"].sort(key=lambda p:p[:2])
    path.write_text(json.dumps(existing,separators=(",",":"))+"\n",encoding="utf-8",newline="\n")

"""Author-space basin furniture; consumers share one plan and letter mesh."""
from dataclasses import dataclass
import json
from math import hypot

from shapely import constrained_delaunay_triangles
from shapely.affinity import affine_transform, scale, translate
from shapely.geometry import LineString, Polygon, box, shape
from shapely.geometry.polygon import orient
from twinview_compile.mesh import Part, cylinder, flat, walls


@dataclass(frozen=True)
class BasinWall:
    name: str
    basin: object
    plan: object
    height: float
    water_level: float
    surfaces: dict


def plan_frame(basin, *, long_axis=False):
    # One existing boundary fixes both the bearing and the extent.
    a = list(basin.minimum_rotated_rectangle.exterior.coords)[:4]
    edges = [(x1-x0, y1-y0) for (x0,y0),(x1,y1) in zip(a,a[1:]+a[:1])]
    ux,uy = (max if long_axis else min)(edges,key=lambda t:hypot(*t))
    if ux < 0:
        ux,uy=-ux,-uy
    length = hypot(ux,uy)
    ux,uy=ux/length,uy/length
    cx,cy=basin.centroid.coords[0]
    return (
        affine_transform(basin,(ux,uy,-uy,ux,-cx*ux-cy*uy,cx*uy-cy*ux)),
        (ux,-uy,uy,ux,cx,cy),
    )


def glyph_relief(part, glyphs, front, begin, end, height, spec, transform):
    span=(end-begin)*spec['fraction_of_width']
    size=height*spec['fraction_of_height']
    base=height*spec['base_fraction']
    position=lambda u,v,y:(transform[0]*u+transform[1]*v+transform[4],
                            transform[2]*u+transform[3]*v+transform[5],y)
    for i,glyph in enumerate(glyphs):
        shapes=[Polygon(g['outer'],g['holes']) for g in glyph['polygons']]
        lo=min(p.bounds[0] for p in shapes); hi=max(p.bounds[2] for p in shapes)
        at=(begin+end)/2+((i+.5)/len(glyphs)-.5)*span-(lo+hi)*size/2
        for poly in shapes:
            scaled=translate(scale(poly,xfact=size,yfact=size,origin=(0,0)),at,base)
            lean=scaled.simplify(.005*height,preserve_topology=True)
            if (len(lean.interiors)!=len(scaled.interiors)
                    or scaled.boundary.hausdorff_distance(lean.boundary)>.0051*height
                    or abs(lean.area/scaled.area-1)>.02):
                lean=scaled
            if not begin < lean.bounds[0] < lean.bounds[2] < end or lean.bounds[3]>=height:
                raise ValueError('basin lettering escapes its hosting stone face')
            region=orient(lean)
            seen=front-spec['projection_m']
            for face in constrained_delaunay_triangles(region).geoms:
                a,b,c=list(orient(face).exterior.coords)[:3]
                part.tri(*(position(u,seen,y) for u,y in (a,b,c)),a,b,c)
            for loop in (region.exterior,*region.interiors):
                for a,b in zip(loop.coords,list(loop.coords)[1:]):
                    u,y=a; v,z=b
                    part.quad(position(u,front,y),position(v,front,z),position(v,seen,z),
                              position(u,seen,y),a,b,b,a)


def basin_walls(root, layers, local):
    src=root/'twin/landscape/basin-walls.json'
    if not src.is_file():
        return
    places={f['properties']['id']:f for f in layers['waters']}
    levels={f['properties']['water']:f['properties']['water_level_m']
            for f in layers['terrain'] if f['properties'].get('water')}
    datum,=(f['properties']['height_m'] for f in layers['terrain']
            if f['properties']['kind']=='datum')
    for spec in json.loads(src.read_bytes()):
        key=spec['basin']; basin=local(shape(places[key]['geometry']))
        uv,transform=plan_frame(basin)
        lo,v0,hi,v1=uv.bounds
        front=v0+(v1-v0)*spec['front_from_south']; back=front+spec['depth_m']
        limits=[uv.intersection(LineString([(lo-1,v),(hi+1,v)])).bounds
                for v in (front,(front+back)/2,back)]
        inset=spec['end_inset_m']
        left=max(b[0] for b in limits)+inset; right=min(b[2] for b in limits)-inset
        plan=affine_transform(box(left,front,right,back),transform)
        if not basin.contains(plan) or 0.75<plan.area/basin.area:
            raise ValueError('transverse wall must fit within its registered basin')
        height=(right-left)/spec['width_h_ratio']; cap=spec['cap_m']
        if not 0 < cap < height:
            raise ValueError('basin wall cap must fit within its face')
        mat,trim=spec['body_material'],spec['cap_material']
        body,crest=Part(mat),Part(trim)
        walls(body,plan,-.14,height-cap,occlude_foot=False);flat(body,plan,-.14,up=False)
        walls(crest,plan,height-cap,height,occlude_foot=False);flat(crest,plan,height)
        sign=spec['sign']
        glyph_data=json.loads((root/'twin/vocabulary/glyphs'/f"{sign['glyphs']}.json").read_bytes())
        letters=Part(glyph_data['material'])
        glyph_relief(letters,glyph_data['glyphs'],front,left,right,height,sign,transform)
        yield BasinWall(spec['id'],basin,plan,height,levels[key]-datum,
                        {p.material:p.positions for p in (body,crest,letters)})


def portal_specs(root):
    src=root/'twin/landscape/portals.json'
    records=json.loads(src.read_bytes()) if src.is_file() else []
    out={(s['owner'],s['part']):s for s in records}
    if len(out)!=len(records):
        raise ValueError('duplicate portal appearance')
    return out


def portal_mesh(out, owner, spec, forms):
    """Draw circular cladding on mapped centres; report existing shaft volumes."""
    spans=forms[spec['shafts']]
    (canopy,soffit,_),=forms[spec['canopy']]
    if not spans or not all(low == 0 and low < high < soffit for _,low,high in spans):
        raise ValueError(f'{owner}: portal shafts must support the mapped roof')
    faces=spec['shaft_faces']
    if not 12 <= faces <= 32:
        raise ValueError('shaft mesh exceeds local detail budget')
    metal=out.part(spec['shaft_material'])
    for shaft,low,high in spans:
        points=list(shaft.minimum_rotated_rectangle.exterior.coords)[:4]
        radius=min(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1]))/2
        e,n=shaft.centroid.coords[0]
        cylinder(metal,e,n,radius,low,high,faces,True)
    strip_material=out.part(spec['reveal_material'])
    uv,transform=plan_frame(canopy,long_axis=True)
    lo,v0,hi,v1=uv.bounds
    d=spec['reveal_projection_m']
    # Narrow shadow reveal beneath the south fascia; roof/threshold authored
    # geometry and the retained headroom are not rescaled for the picture.
    strip=affine_transform(box(lo+.1,v0-d,hi-.1,v0+d/4),transform)
    base=soffit-spec['reveal_height_m']
    walls(strip_material,strip,base,soffit,occlude_foot=False)
    flat(strip_material,strip,base,up=False)
    return spans

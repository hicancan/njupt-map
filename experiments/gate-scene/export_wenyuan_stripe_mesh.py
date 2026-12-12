"""Create a stamped diagnostic pack: one shared white material, no second top layer."""
import argparse
from collections import defaultdict
from hashlib import sha1, sha256
from io import BytesIO
from itertools import groupby
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageColor
from shapely import box, constrained_delaunay_triangles, coverage_union_all, union_all
from shapely.geometry import LineString, Polygon

from audit_wenyuan_stripe_top_mesh import inputs
from derive_mobility import build
from export_wenyuan_stripe_fixture import CAMPUS, PAINT, ROOT, STAMP, archive_bytes
from src.world.landmarks import write_tiled_obj

WHITE = 'campus_experiment_stripe_white.png'
LIFE = 'luanti/games/njupt/mods/campus_life/'
GRID = 8
TILE = 4


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('ascii')


def revalidate(scene, files, columns):
    """Re-derive all seven routes and reject even one support footprint in their sweeps."""
    routes = build(scene)
    assert routes == json.loads(files[LIFE+'tracks.json']) and len(routes['tracks']) == 7
    area = coverage_union_all([box(x,z,x+1,z+1) for x,z,*_ in columns])
    distances = {}
    for track in routes['tracks']:
        # Walker .28 m; cycle hypot(.88,.36) m + 1 cm simplification allowance.
        line = LineString([(x+.5,z+.5) for x,z in track['xz']])
        distance = area.distance(line)
        assert distance > 1.0, track['way']
        distances[track['way']] = distance
    return distances


def partition(spec):
    heights, tiles = {}, defaultdict(dict)
    for x,z,y,_,key in spec['columns']:
        tile = x//TILE, z//TILE, y
        assert (x,z) not in tiles[tile]
        tiles[tile][x,z] = spec['nodes'][key]['boxes']
        for a,b,c,d,e,f in tiles[tile][x,z]:
            assert b == -.5
            for i in range(round((a+.5)*GRID),round((d+.5)*GRID)):
                for j in range(round((c+.5)*GRID),round((f+.5)*GRID)):
                    cell = x*GRID+i,z*GRID+j
                    assert cell not in heights
                    heights[cell] = y+e
    assert len(heights) == len(spec['columns'])*GRID**2
    return heights, tiles


def exposed_sides(scene, heights, cells, y):
    """Only exposed intervals face out. Do not paint or stencil any side."""
    runs = defaultdict(list)
    for x,z in cells:
        for i in range(GRID*x,GRID*(x+1)):
            for j in range(GRID*z,GRID*(z+1)):
                top = heights[i,j]
                for dx,dz in ((1,0),(0,1),(-1,0),(0,-1)):
                    other = heights.get((i+dx,j+dz))
                    if other is None:
                        other = scene.cell((i+dx)//GRID,(j+dz)//GRID)[0]
                    low = max(y-.5,other)
                    if low < top:
                        u,v = (i,j) if dx else (j,i)
                        runs[dx,dz,u+int(dx+dz>0),low,top].append(v)
    for (dx,dz,u,low,top), vv in runs.items():
        for _,group in groupby(enumerate(sorted(vv)),key=lambda pair:pair[1]-pair[0]):
            line = [k for _,k in group]
            v0,v1 = line[0]/GRID, (line[-1]+1)/GRID
            if dx < 0 or dz > 0:
                v0,v1 = v1,v0
            a,b = ((u/GRID,v0),(u/GRID,v1)) if dx else ((v0,u/GRID),(v1,u/GRID))
            yield [(*a,low),(*b,low),(*b,top)]
            yield [(*a,low),(*b,top),(*a,top)]


def tops(cells, y, paint):
    levels = defaultdict(list)
    for (x,z), parts in cells.items():
        for a,_,c,d,e,f in parts:
            levels[y+e].append(box(x+.5+a,z+.5+c,x+.5+d,z+.5+f))
    for height, faces in levels.items():
        whole = union_all(faces).simplify(0)
        white = whole.intersection(paint)
        dark = whole.difference(paint)
        assert abs(dark.area + white.area - whole.area) < 1e-8
        assert dark.intersection(white).area < 1e-9
        for mat,coverage in (('road',dark),('white',white)):
            triangles = constrained_delaunay_triangles(coverage)
            assert abs(triangles.area - coverage.area) < 1e-8
            for tri in triangles.geoms:
                a,b,c = list(tri.exterior.coords)[:3]
                if not tri.exterior.is_ccw:
                    b,c = c,b
                yield mat, [(*pt,height) for pt in (a,b,c)]


def write_chunk(path, cells, y, paint, heights, scene, asphalt):
    x,z = min(cells,key=lambda q:sum((q[0]-i)**2+(q[1]-j)**2 for i,j in cells))
    rows = {'road':[], 'white':[]}
    for mat,tri in tops(cells,y,paint):
        rows[mat].append(tri)
    surfaces = sum(map(len,rows.values()))
    rows['road'].extend(exposed_sides(scene,heights,cells,y))
    # In world coordinates the Luanti node centre is x+.5,z+.5.
    # UV axes stay tied to the ground even for chunk-wide merged faces.
    tex = {}
    for mat,tris in rows.items():
        tex[mat] = []
        for tri in tris:
            if mat == 'white':
                coords = [(.5,.5)]*3
            elif len({p[2] for p in tri}) == 1:
                coords = [(u-x,v-z) for u,v,_ in tri]
            else:
                coords = [(u+v-x-z,h-y) for u,v,h in tri]
            tex[mat].append(coords)
    count,groups = write_tiled_obj(path,rows,(x+.5,y,z+.5),tex)
    assert count == sum(map(len,rows.values()))
    return (x,z), [asphalt if g=='road' else WHITE for g in groups], surfaces, count-surfaces


def audit_serialized(data, anchor, tiles, cells, paint, asphalt):
    """Reconstruct actual quantized OBJ geometry. Fail on gaps, overlaps or white sides."""
    x,y,z = anchor
    vertices, groups, tops_by_y, marks = [], [], defaultdict(list), []
    for line in data.decode('ascii').splitlines():
        op,*args = line.split()
        if op == 'v':
            a,b,c = map(float,args)
            vertices.append((round(x+.5-a,4),round(z+.5+c,4),round(y+b,4)))
        if op == 'g':
            groups.append(args[0])
        if op != 'f':
            continue
        tri = [vertices[int(s.split('/')[0])-1] for s in args]
        assert len(tri)==3
        pigment = tiles[len(groups)-1]
        if len({p[2] for p in tri})!=1:
            assert pigment == asphalt
            continue
        poly = Polygon([p[:2] for p in tri])
        assert poly.is_valid and poly.exterior.is_ccw
        tops_by_y[tri[0][2]].append(poly)
        if pigment == WHITE:
            marks.append(poly)
    assert len(groups) == len(tiles)
    domain = coverage_union_all([box(i,j,i+1,j+1) for i,j in cells])
    assert abs(sum(p.area for polys in tops_by_y.values() for p in polys)-domain.area)<1e-8
    for h,polys in tops_by_y.items():
        surface = union_all(polys)
        expected = union_all([box(i+.5+a,j+.5+c,i+.5+d,j+.5+f)
                              for (i,j),parts in cells.items()
                              for a,_,c,d,e,f in parts if y+e==h])
        assert surface.symmetric_difference(expected).area < 1e-8
        assert abs(surface.area-sum(p.area for p in polys)) < 1e-8
    painted = union_all(marks)
    assert painted.symmetric_difference(domain.intersection(paint)).area < .002
    return painted


def export(base,fixture,cad,out):
    scene, source, previous, spec, crossing, paint = inputs(base,fixture,cad)
    files = dict(source)
    files[CAMPUS+'finished.lua'] = previous[CAMPUS+'finished.lua']
    files[CAMPUS+'stripe-fixture.lua'] = Path(__file__).with_name('wenyuan_stripe_mesh.lua').read_bytes()
    distances = revalidate(scene,source,spec['columns'])
    shapes, columns, projected = {}, [], []
    asphalt, = {r['asphalt'] for r in spec['nodes'].values()}
    materials = json.loads((ROOT/'twin/vocabulary/materials.json').read_bytes())
    stream = BytesIO()
    Image.new('RGB',(8,8),ImageColor.getrgb(materials[PAINT]['base_color'])).save(stream,format='PNG')
    files[CAMPUS+'textures/'+WHITE] = stream.getvalue()
    heights, tiles = partition(spec)
    surfaces = sides = 0
    with TemporaryDirectory() as tmp:
        for tile,cells in sorted(tiles.items()):
            y = tile[2]
            name = 'campus_qaw_' + '_'.join(map(str,tile)) + '.obj'
            path = Path(tmp)/name
            (x,z), textures, nt, ns = write_chunk(path,cells,y,paint,heights,scene,asphalt)
            data = path.read_bytes()
            projected.append(audit_serialized(data,(x,y,z),textures,cells,paint,asphalt))
            files[CAMPUS+'models/'+name] = data
            surfaces += nt
            sides += ns
            for (i,j),parts in cells.items():
                entry = {'boxes':parts}
                if (i,j) == (x,z):
                    entry.update(mesh=name,tiles=textures)
                key = sha256(encode(entry)).hexdigest()[:20]
                shapes[key] = entry
                columns.append([i,j,y,y+max(q[4] for q in parts),key])
    marks = union_all(projected)
    assert marks.geom_type=='MultiPolygon' and len(marks.geoms)==len(crossing.stripes)
    assert marks.symmetric_difference(paint).area < .03
    assert len(columns)==len(spec['columns'])
    files[CAMPUS+'stripe-fixture.json'] = encode(dict(schema='wenyuan-mesh-fixture/1',columns=columns,nodes=shapes))
    keys = ['campus.json','campus.bin','finished.json','finished.lua','stripe-fixture.lua','stripe-fixture.json']
    check = {k:sha1(files[CAMPUS+k]).hexdigest() for k in keys}
    check['tracks.json'] = sha1(files[LIFE+'tracks.json']).hexdigest()
    files[CAMPUS+'stripe-check.json'] = encode(check)
    files[STAMP] = b'DIAGNOSTIC ONLY: Wenyuan co-planar stripe mesh; not a release.\n'
    assert {k for k in source if source[k]!=files[k]} == {CAMPUS+'finished.lua'}
    new_textures = {k for k in files.keys()-source.keys() if '/textures/' in k}
    assert new_textures=={CAMPUS+'textures/'+WHITE}
    payload = archive_bytes(files)
    receipt = dict(base_sha256=scene.sha, fixture_sha256=sha256(payload).hexdigest(),
                   actual_columns=len(columns), collision_boxes=sum(len(shapes[r[4]]['boxes']) for r in columns),
                   mesh_nodes=len(tiles), registered_nodes=len(shapes), top_triangles=surfaces,
                   side_triangles=sides, added_texture_names=[WHITE], track_clearance_m=distances,
                   supported_bars=len(marks.geoms), serialized_white_m2=marks.area,
                   quantization_diff_m2=marks.symmetric_difference(paint).area,
                   bytes=len(payload), packed_delta_bytes=len(payload)-base.stat().st_size,
                   raw_obj_bytes=sum(len(files[k]) for k in files.keys()-source.keys() if k.endswith('.obj')))
    out.mkdir(parents=True,exist_ok=True)
    (out/'fixture.pack').write_bytes(payload)
    (out/'export.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(receipt,ensure_ascii=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base','fixture','cad','out'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('assertions required for verification')
    export(args.base,args.fixture,json.loads(args.cad.read_bytes()),args.out)

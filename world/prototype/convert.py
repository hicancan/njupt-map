"""Rasterize njupt-map's authored layers into a 1 m voxel base for the Luanti `campus` mod.

Usage: convert.py <njupt-map root> <mod dir>
Writes <mod dir>/campus.bin (zstd) and <mod dir>/campus.json (header), and textures/.
Luanti axes: +x east, +z north, +y up; one node = one metre; y=0 is the campus datum.
"""
import json, struct, sys, colorsys
from pathlib import Path
import numpy as np, zstandard
from scipy.interpolate import griddata
from shapely import contains_xy, buffer
from shapely.geometry import shape, Polygon, MultiPolygon
from shapely.ops import transform, unary_union
from pyproj import Transformer
from PIL import Image

root, mod = Path(sys.argv[1]), Path(sys.argv[2])
L = lambda n: json.loads((root / 'map/layers' / f'{n}.geojson').read_text(encoding='utf-8'))['features']
TO_M = Transformer.from_crs('EPSG:4326', 'EPSG:32650', always_xy=True).transform
campus0 = shape(L('campuses')[0]['geometry'])
c = transform(TO_M, campus0).centroid
ORIGIN = (round(c.x, 3), round(c.y, 3))
local = lambda g: transform(lambda x, y, z=None: (TO_M(x, y)[0] - ORIGIN[0], TO_M(x, y)[1] - ORIGIN[1]), g)

campus = local(campus0)
MARGIN = 40
x0, z0, x1, z1 = [int(np.floor(v)) for v in campus.bounds[:2]] + [int(np.ceil(v)) for v in campus.bounds[2:]]
x0, z0, x1, z1 = x0 - MARGIN, z0 - MARGIN, x1 + MARGIN, z1 + MARGIN
W, H = x1 - x0, z1 - z0
gx, gz = np.meshgrid(np.arange(W) + x0 + 0.5, np.arange(H) + z0 + 0.5)  # [H, W], row = z

def mask(geom):
    m = np.zeros((H, W), bool)
    if geom.is_empty: return m
    b = geom.bounds
    i0, i1 = max(0, int(b[0] - x0) - 1), min(W, int(b[2] - x0) + 2)
    j0, j1 = max(0, int(b[1] - z0) - 1), min(H, int(b[3] - z0) + 2)
    if i0 >= i1 or j0 >= j1: return m
    m[j0:j1, i0:i1] = contains_xy(geom, gx[j0:j1, i0:i1], gz[j0:j1, i0:i1])
    return m

# ---- terrain: heights relative to the datum point
terr = L('terrain')
datum = next(f['properties']['height_m'] for f in terr if f['properties']['kind'] == 'datum')
pts = [(local(shape(f['geometry'])), f['properties']) for f in terr]
ctrl = [(p.x, p.y, q['height_m'] - datum) for p, q in pts if q['kind'] in ('datum', 'grade', 'relief')]
P, V = np.array([c[:2] for c in ctrl]), np.array([c[2] for c in ctrl])
ground = griddata(P, V, (gx, gz), method='linear')
near = griddata(P, V, (gx, gz), method='nearest')
ground = np.where(np.isnan(ground), near, ground)

# ---- surface classes (later layers overwrite earlier ones)
SURF = ['grass', 'green', 'paving', 'concrete', 'asphalt', 'path', 'steps', 'water']
S = {n: i for i, n in enumerate(SURF)}
surf = np.full((H, W), S['grass'], np.uint8)
for name, cls in (('greens', 'green'), ('surfaces', 'paving'), ('sports', 'concrete')):
    for f in L(name): surf[mask(local(shape(f['geometry'])))] = S[cls]
ways = json.loads((root / 'twin/landscape/ground.json').read_text(encoding='utf-8'))['ways']
order = ['path', 'curated_path', 'footway', 'track', 'steps', 'pedestrian', 'living_street', 'service', 'unclassified', 'residential', 'tertiary', 'secondary']
by_kind = {}
for f in L('ways'):
    k = f['properties']['kind']
    if ways.get(k) and f.get('geometry'): by_kind.setdefault(k, []).append(local(shape(f['geometry'])))
for k in order:
    if k not in by_kind: continue
    cls = {'asphalt': 'asphalt', 'granite-grey': 'steps', 'concrete-light': 'concrete'}.get(ways[k]['material'], 'path')
    surf[mask(unary_union([buffer(g, ways[k]['width_m'] / 2, cap_style='flat') for g in by_kind[k]]))] = S[cls]
waterlvl = np.full((H, W), np.nan)
for f in L('waters'):
    g = local(shape(f['geometry'])); m = mask(g)
    lvl = next(q['water_level_m'] for p, q in pts if q.get('water') == f['properties']['id']) - datum
    surf[m] = S['water']; waterlvl[m] = lvl; ground[m] = np.minimum(ground[m], lvl - 2)

# ---- buildings from massing forms (base/top relative to the building's lowest ground)
blds = {f['properties']['id']: (local(shape(f['geometry'])), f['properties']) for f in L('buildings')}
names = ['']
bidx = np.zeros((H, W), np.uint16); bbase = np.zeros((H, W), np.int16); btop = np.full((H, W), -32768, np.int16)
bcol = np.zeros((H, W), np.uint8)
palette = {}

def wall_colour(bid, form_col):
    slug = bid.split('/', 1)[-1]
    gram = root / 'twin/buildings' / f'{slug}.json'
    mats = json.loads((root / 'twin/vocabulary/materials.json').read_text(encoding='utf-8'))
    if gram.exists():
        w = json.loads(gram.read_text(encoding='utf-8')).get('wall')
        if isinstance(w, str) and w in mats: return mats[w]['base_color']
    return form_col or '#D8D4CC'

def quant(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    q = tuple(min(255, (v // 24) * 24 + 12) for v in (r, g, b))
    if q not in palette: palette[q] = len(palette)
    return palette[q]

forms = {}
for f in L('building_forms'): forms.setdefault(f['properties']['building'], []).append(f)
for bid, (g, p) in sorted(blds.items()):
    parts = forms.get(bid) or [{'geometry': None, 'properties': {'base': p.get('min_height_m') or 0, 'top': p.get('height_m') or 6, 'color': None}}]
    fp = mask(g)
    pm = [fp if f['geometry'] is None else mask(local(shape(f['geometry']))) for f in parts]
    m = fp | np.logical_or.reduce(pm)
    if not m.any(): continue
    names.append(p.get('name') or bid.split('/')[-1]); k = len(names) - 1
    floor = int(np.floor(np.nanmin(ground[m]))) + 1
    ground[m] = floor - 1  # a building stands on flat ground at its lowest point
    for f, fm in zip(parts, pm):
        q = f['properties']; top = floor + max(3, int(round(q['top']))); base = floor + int(round(q['base'] or 0))
        hit = fm & (btop < top)
        bidx[hit] = k; btop[hit] = top; bbase[hit] = base
        bcol[hit] = quant(wall_colour(bid, q.get('color')))

gi = np.round(ground).astype(np.int16)
wl = np.where(np.isnan(waterlvl), -32768, np.round(waterlvl)).astype(np.int16)

# ---- named places for the HUD and spawn
places = []
for f in L('places'):
    if f.get('geometry') and f['geometry']['type'] == 'Point':
        q = local(shape(f['geometry'])); places.append([round(q.x, 1), round(q.y, 1), f['properties'].get('name', '')])
doors = []
for f in L('entrances'):
    if f.get('geometry') and f['geometry']['type'] == 'Point':
        q = local(shape(f['geometry'])); doors.append([int(np.floor(q.x)), int(np.floor(q.y))])
gate = next(([x, z] for x, z, n in places if n == '南门'), [0, 0])
dry = (surf != S['water']) & (bidx == 0)
d2 = (gx - gate[0]) ** 2 + (gz - gate[1]) ** 2 + np.where(dry, 0, 1e12)
j, i = np.unravel_index(np.argmin(d2), d2.shape)
spawn = [float(gx[j, i]), float(gz[j, i])]

blob = b''.join(a.astype('<' + a.dtype.str[1:]).tobytes() for a in (gi, wl, surf, bidx, bbase, btop, bcol))
(mod / 'campus.bin').write_bytes(zstandard.ZstdCompressor(level=19).compress(blob))
header = {'x0': x0, 'z0': z0, 'w': W, 'h': H, 'origin_easting_northing': ORIGIN, 'surfaces': SURF,
          'arrays': ['ground:i16', 'water:i16', 'surf:u8', 'building:u16', 'base:i16', 'top:i16', 'colour:u8'],
          'names': names, 'palette': ['#%02X%02X%02X' % c for c, _ in sorted(palette.items(), key=lambda kv: kv[1])],
          'spawn': spawn, 'places': places, 'doors': doors}
(mod / 'campus.json').write_text(json.dumps(header, ensure_ascii=False), encoding='utf-8')

# ---- original textures: one 16x16 tile per material, noise over the authored base colour
tex = mod / 'textures'; tex.mkdir(exist_ok=True)
rng = np.random.default_rng(7)
def tile(name, hexc, var=0.07, pattern=None):
    base = np.array([int(hexc[i:i + 2], 16) for i in (1, 3, 5)], float)
    n = rng.normal(0, var, (16, 16, 1))
    img = base * (1 + n)
    if pattern == 'brick':
        img[[3, 7, 11, 15], :, :] *= 0.86
        for r in range(4): img[r * 4:(r + 1) * 4, (r % 2) * 8, :] *= 0.86
    if pattern == 'glass':
        img[:, :, :] = base; img[0, :] = img[:, 0] = base * 0.7; img[2:5, 3, :] = img[3, 2:5, :] = 235
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(tex / f'campus_{name}.png')
for n, col in (('paving', '#B9B6AE'), ('concrete', '#C9C6BF'), ('asphalt', '#3A3C3F'), ('path', '#A8A296'), ('steps', '#8F8D88'), ('slab', '#9C9890')):
    tile(n, col)
tile('glass', '#7FA9C9', pattern='glass')
for c, i in palette.items(): tile(f'wall_{i}', '#%02X%02X%02X' % c, 0.04, 'brick')
print(f'{W}x{H} cells, {len(names) - 1} buildings, {len(palette)} wall colours, {len(blob) / 1e6:.1f} MB raw,'
      f' {(mod / "campus.bin").stat().st_size / 1e6:.2f} MB packed, ground {gi.min()}..{gi.max()}, spawn {spawn}')

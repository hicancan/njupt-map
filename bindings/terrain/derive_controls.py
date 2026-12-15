"""Extract authored elevation controls from the locally held Copernicus public DSM.

Requires the project's standard NumPy, Pillow, PyProj and Shapely dependencies.
The tile is never copied to the output. Run with --write to emit the point layer.
"""
import argparse
import hashlib
import json
from math import ceil, floor
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from shapely import contains_xy, union_all
from shapely.geometry import Point, Polygon, box, shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import M_TO_WGS, WGS_TO_M, project_local, load_layers

TILE_SHA256 = 'a630f65dd4c957f56ce2c6d1263156bb625dbf71949cd8f58f272ed43eae465b'
DSM_LAKES = ('仙林/waters/001', '仙林/waters/005', '仙林/waters/006', '仙林/waters/012')


def raster(tiff, origin, bounds):
    with Image.open(tiff) as pic:
        dx, dy, _ = pic.tag_v2[33550]
        px, py, _, lon0, lat0, _ = pic.tag_v2[33922]
        keys = np.asarray(pic.tag_v2[34735][4:]).reshape(-1, 4)
        if (px, py) != (0., 0.) or not any(tuple(row) == (1025, 0, 1, 2) for row in keys):
            raise ValueError('expected an unrotated point-sampled elevation tile')
        x1, y1, x2, y2 = bounds
        corners = [M_TO_WGS(x+origin[0], y+origin[1]) for x in (x1,x2) for y in (y1,y2)]
        lons, lats = np.asarray(corners).T
        i0 = floor((min(lons)-lon0)/dx); i1 = ceil((max(lons)-lon0)/dx)+1
        j0 = floor((lat0-max(lats))/dy); j1 = ceil((lat0-min(lats))/dy)+1
        a, b = np.meshgrid(lon0+np.arange(i0,i1)*dx, lat0-np.arange(j0,j1)*dy)
        east, north = WGS_TO_M(a, b)
        z = np.asarray(pic.crop((i0,j0,i1,j1)), dtype=float)
    xy = (east-origin[0]).ravel(), (north-origin[1]).ravel()
    return np.column_stack(xy), z.ravel()


def quantile(values, weights, q):
    order = np.argsort(values)
    v = values[order]; w = weights[order]; c = np.cumsum(w)
    return float(np.interp(q*c[-1], c-.5*w, v))


def estimate(x, y, xy, raster_z, hill_weight):
    """Local detrended lower percentile, followed by rated canopy suppression."""
    delta = xy-[x,y]
    distance = np.linalg.norm(delta, axis=1)
    radius = 63 if hill_weight else 94
    ix = np.argsort(distance)[:46]
    good = ix[distance[ix] <= radius*1.5]
    ix = good if len(good) >= 14 else ix[:14]
    u, v = delta[ix].T/radius
    design = np.column_stack([np.ones(len(ix)),u,v])
    weights = np.exp(-.5*np.square(distance[ix]/(radius*.59)))
    heights = raster_z[ix]
    adjusted = weights.copy()
    for _ in range(4):
        w = np.sqrt(adjusted)
        c = np.linalg.lstsq(design*w[:,None], heights*w, rcond=None)[0]
        residual = heights-design@c
        centre = quantile(residual, weights, .5)
        # A positive outlier is more likely to be a tree or an uncharted roof.
        scale = max(1.2, quantile(np.abs(residual-centre), weights, .5)*1.4826)
        adjusted = weights/np.maximum(1., np.abs(residual-centre)/(scale*np.where(residual>centre,1.1,2.0)))
    base = float(np.clip(c[0]+quantile(residual, weights, .30), min(heights)-1., max(heights)+1.))
    return round((base-3.0*hill_weight)*2)/2.


def derive(root, tiff):
    if hashlib.sha256(tiff.read_bytes()).hexdigest() != TILE_SHA256:
        raise ValueError('unexpected elevation tile edition or checksum')
    layers = load_layers(root)
    boundary = shape(layers['campuses'][0]['geometry'])
    ideal = project_local(boundary, [0.,0.]).centroid
    origin = [round(ideal.x,3),round(ideal.y,3)]
    local = lambda f: project_local(shape(f['geometry']), origin)
    campus = local(layers['campuses'][0])
    greens = {f['properties']['id']:local(f) for f in layers['greens']}
    hill = greens['仙林/greens/018']
    woodland = json.loads((root/'twin/landscape/woodlands.json').read_bytes())[0]
    anchor = next(local(f) for f in layers['places'] if f['properties']['id']==woodland['anchor'])
    canopy = Polygon([(anchor.x+x,anchor.y+y) for x,y in woodland['extent_m']]).intersection(hill)
    xz, raw = raster(tiff, origin, (-2040,-2040,2040,2040))
    x,y = xz.T
    structures = union_all([local(f).buffer(8.) for k in ('buildings','context_buildings') for f in layers[k]])
    waters = {f['properties']['id']:local(f) for f in layers['waters']}
    mask = structures.union(union_all(list(waters.values())).buffer(3.))
    valid = np.isfinite(raw) & ~contains_xy(mask,x,y)
    zones = {}
    def setpt(x,y,kind,z=None):
        if z is None:
            p = Point(x,y)
            # Fade the assumed correction at the observed forest margin; leave
            # the adjoining open hill and playing fields uncorrected.
            w = min(1.,max(0., (26.-canopy.distance(p))/26.))
            if not hill.buffer(30).covers(p):
                w = 0.
            z = estimate(x,y,xz[valid],raw[valid],w if w>1e-4 else 0.)
        zones[(x,y)] = kind,float(z)

    # Coarse outer context and intermediate campus spacing, denser only in Ding Hill.
    for xg in range(-1800,1801,450):
        for yg in range(-1800,1801,450):
            if campus.distance(Point(xg,yg)) >= 170:
                setpt(xg,yg,'grade')
    for xg in range(-790,741,180):
        for yg in range(-1150,1096,180):
            p = Point(xg,yg)
            if campus.distance(p) <= 230 and hill.distance(p) > 30:
                setpt(xg,yg,'grade')
    for xg in range(-260,251,65):
        for yg in range(-284,455,65):
            if hill.distance(Point(xg,yg)) <= 30:
                setpt(xg,yg,'relief')

    # Special case: the native edited-water returns are historic. Estimate a
    # working level from a dry plaza grade tied to the constructed retaining
    # reveal. The plaza span excludes the end screened by the south portico.
    plaza = Polygon(next(local(f).coords for f in layers['ways']
                         if f['properties']['id'] == '仙林/way/004'))
    west,south,east,north = plaza.bounds
    open_plaza = plaza.intersection(box(west,south+85.,east,south+245.))
    plaza_returns = raw[valid & contains_xy(open_plaza,x,y)]
    if len(plaza_returns) < 4:
        raise ValueError('too few non-building dry plaza samples for the crest tie')
    plaza_crest = round(float(np.median(plaza_returns))*2)/2.
    bank = .5
    controls = []
    for key,poly in sorted(waters.items()):
        p = poly.representative_point()
        if key == DSM_LAKES[0]:
            h = plaza_crest-bank
            basis = 'dry-plaza-grade-minus-bank'
            n = len(plaza_returns)
        elif key == '仙林/waters/003':
            # Preserve the published ceremonial pool's separate, approximate
            # 15.70 m model level to the existing half-metre author increment.
            h = 15.5
            basis = 'previous-pool-grade-inferred'
            n = 0
        elif key in DSM_LAKES:
            # Read only interior returns of the other large edited lakes.
            samples = raw[contains_xy(poly.buffer(-16.),x,y)]
            if len(samples) < 4:
                raise ValueError(f'{key}: too few interior elevation returns')
            h = round(float(np.quantile(samples,.25))*2)/2.
            basis = 'interior-dsm'
            n = len(samples)
        else:
            # An unresolvable small mapped pond still has one explicit trial
            # level. Anchor to the lower third of its surrounding grade.
            r = max(getattr(poly,'geoms',[poly]),key=lambda g:g.area).exterior
            heights = []
            for at in np.linspace(0.,r.length,8,endpoint=False):
                q = r.interpolate(at)
                heights.append(estimate(q.x,q.y,xz[valid],raw[valid],0.))
            h = round(float(np.quantile(heights,1/3))*2)/2.
            basis = 'nearby-grade-inferred'
            n = len(heights)
        controls.append((key,p.x,p.y,h,bank if key==DSM_LAKES[0] else 0.,n,basis))
    setpt(0.,0.,'datum')
    out = []
    def feature(fid,x,y,kind,**attrs):
        geometry = {'type':'Point','coordinates':[round(v,7) for v in M_TO_WGS(x+origin[0],y+origin[1])]}
        return {'type':'Feature','geometry':geometry,
                'properties': {'id':fid,'kind':kind,**attrs}}
    for i,((xg,yg),(kind,h)) in enumerate(sorted(zones.items()),1):
        out.append(feature(f'仙林/terrain/{i:03d}',xg,yg,kind,height_m=h))
    for key,x,y,h,bank_h,_,_ in controls:
        out.append(feature(f'仙林/terrain/lake-{key.rsplit("/",1)[1]}',x,y,'water-level',
                           water=key,water_level_m=h,bank_height_m=bank_h))
    return {'type':'FeatureCollection','name':'terrain','features':out}, {
        'origin':origin,'datum_egm2008_m':zones[(0.,0.)][1],
        'heights_egm2008_m':[min(z for _,z in zones.values()),max(z for _,z in zones.values())],
        'water_controls':controls,'plaza_crest_egm2008_m':plaza_crest,
        'plaza_dsm_samples_m':plaza_returns.round(3).tolist(),'control_count':len(zones), 'accepted_dem_cells':int(valid.sum()),
    }


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('tiff', type=Path)
    ap.add_argument('--root', type=Path, default=ROOT)
    ap.add_argument('--write', type=Path, help='point control layer destination; omit for statistics only')
    opts = ap.parse_args()
    data, info = derive(opts.root, opts.tiff)
    if opts.write:
        opts.write.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n',
                             encoding='utf-8', newline='\n')
    print(json.dumps(info,ensure_ascii=False,indent=2))
